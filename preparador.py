#!/usr/bin/env python3
"""Kingdoms asset preparer v1.0 — external module for Muse.

Pipeline stages:
  search    Parse VOZ/LLAMA, search museums/Commons, download and validate candidates.
  prepare   Apply Muse's candidate selection, create character cutouts and requested layers.
  approve   Require final visual QA before writing a COMPLETE inventory.json.

This module never writes to the OpenMontage original or to GitHub. It is designed
for a per-video workspace and fails closed when provenance, files, cutouts, masks,
or QA are missing.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import math
import mimetypes
import re
import sys
import time
import unicodedata
from dataclasses import asdict, dataclass
from io import BytesIO
from pathlib import Path
from typing import Any, Callable, Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen

try:
    from PIL import Image, ImageChops, ImageDraw, ImageOps
except ImportError:  # pragma: no cover - error is exercised by CLI installation check
    Image = ImageChops = ImageDraw = ImageOps = None  # type: ignore[assignment]

VERSION = "1.0.0"
import oleo_estricto
USER_AGENT = "KingdomsAssetPreparer/1.0 (OpenMontage Muse pipeline)"
MAX_DOWNLOAD_BYTES = 35 * 1024 * 1024
MAX_IMAGE_PIXELS = 80_000_000
MIN_LONG_EDGE = 700
MIN_SHORT_EDGE = 300
MAX_SEARCH_ROUNDS = 2
MAX_CANDIDATES_PER_SOURCE_ROUND = 4
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP", "TIFF"}
ALLOWED_DOWNLOAD_HOSTS = {"upload.wikimedia.org", "thumb.wikimedia.org", "images.metmuseum.org", "images2.metmuseum.org", "openaccess-cdn.clevelandart.org", "www.artic.edu", "ids.si.edu", "edan.si.edu", "iiif.micr.io", "www.rijksmuseum.nl"}


class PreparationError(RuntimeError):
    """Expected, user-actionable preparation failure."""


@dataclass(frozen=True)
class Candidate:
    candidate_id: str
    provider: str
    title: str
    page_url: str
    image_url: str
    license_name: str
    license_url: str
    author: str
    credit: str
    description: str
    object_date: str
    mime: str
    width: int
    height: int
    public_domain: bool


class SearchProvider(Protocol):
    name: str

    def search(self, query: str, limit: int) -> list[Candidate]: ...


Downloader = Callable[[str], tuple[bytes, str]]
Segmenter = Callable[[bytes], bytes]


def norm(value: str) -> str:
    value = unicodedata.normalize("NFD", str(value).casefold())
    return "".join(char for char in value if unicodedata.category(char) != "Mn").strip()


def slug(value: str) -> str:
    clean = re.sub(r"[^a-z0-9]+", "-", norm(value)).strip("-")
    if not clean:
        raise PreparationError(f"no se puede crear identificador para recurso: {value!r}")
    return clean[:72]


def _plain(value: Any) -> str:
    if isinstance(value, dict):
        value = value.get("value", "")
    text = html.unescape(re.sub(r"<[^>]+>", " ", str(value or "")))
    return re.sub(r"\s+", " ", text).strip()


def license_allowed(name: str) -> bool:
    """Allow reusable public-domain/CC licenses; reject NC, ND and unknown."""
    value = norm(name).replace("-", " ")
    tokens = set(re.findall(r"[a-z0-9]+", value))
    if not value or tokens.intersection({"nc", "nd"}) or any(
        token in value for token in ("noncommercial", "non commercial", "no derivatives", "all rights reserved", "copyright")
    ):
        return False
    if "public domain" in value or value.startswith("pd") or "cc0" in value or "cc zero" in value:
        return True
    if "creative commons" in value or "cc by" in value:
        return "by" in tokens
    return False


def _get_json(url: str, timeout: int = 25, retries: int = 2) -> dict[str, Any]:
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    last_error: Exception | None = None
    for attempt in range(retries + 1):
        try:
            with urlopen(request, timeout=timeout) as response:
                payload = response.read(8 * 1024 * 1024 + 1)
            if len(payload) > 8 * 1024 * 1024:
                raise PreparationError("respuesta API excede 8 MiB")
            decoded = json.loads(payload.decode("utf-8"))
            if not isinstance(decoded, dict):
                raise PreparationError("respuesta API JSON no es un objeto")
            return decoded
        except (HTTPError, URLError, TimeoutError, UnicodeDecodeError, json.JSONDecodeError) as error:
            last_error = error
            if attempt < retries:
                time.sleep(0.4 * (2 ** attempt))
    raise PreparationError(f"falló consulta API: {last_error}")


def download_image(url: str, max_bytes: int = MAX_DOWNLOAD_BYTES, timeout: int = 35) -> tuple[bytes, str]:
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in ALLOWED_DOWNLOAD_HOSTS:
        raise PreparationError(f"URL de descarga fuera de lista permitida: {url}")
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "image/*"})
    try:
        with urlopen(request, timeout=timeout) as response:
            final_url = urlparse(response.geturl())
            if final_url.scheme != "https" or final_url.hostname not in ALLOWED_DOWNLOAD_HOSTS:
                raise PreparationError(f"redirección fuera de lista permitida: {response.geturl()}")
            content_type = response.headers.get_content_type()
            payload = response.read(max_bytes + 1)
    except (HTTPError, URLError, TimeoutError) as error:
        raise PreparationError(f"descarga fallida: {error}") from error
    if len(payload) > max_bytes:
        raise PreparationError(f"imagen excede límite de {max_bytes} bytes")
    if not payload:
        raise PreparationError("descarga vacía")
    return payload, content_type


class CommonsProvider:
    name = "Wikimedia Commons"

    def search(self, query: str, limit: int) -> list[Candidate]:
        params = {
            "action": "query", "format": "json", "generator": "search",
            "gsrsearch": query, "gsrnamespace": "6", "gsrlimit": str(min(limit * 5, 50)),
            "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata", "iiurlwidth": "1800",
        }
        payload = _get_json("https://commons.wikimedia.org/w/api.php?" + urlencode(params))
        if "error" in payload:
            error = payload.get("error") or {}
            raise PreparationError(f"Commons API error {error.get('code', 'desconocido')}: {error.get('info', '')}")
        pages = payload.get("query", {}).get("pages", {})
        candidates: list[Candidate] = []
        for page in pages.values() if isinstance(pages, dict) else []:
            image_info = (page.get("imageinfo") or [{}])[0]
            metadata = image_info.get("extmetadata", {})
            license_name = _plain(metadata.get("LicenseShortName"))
            if not license_allowed(license_name):
                continue
            image_url = image_info.get("thumburl") or image_info.get("url")
            page_url = image_info.get("descriptionurl") or ""
            if not image_url or not page_url:
                continue
            title = str(page.get("title", ""))
            candidates.append(Candidate(
                candidate_id=f"commons:{title}", provider=self.name, title=title,
                page_url=page_url, image_url=image_url, license_name=license_name,
                license_url=_plain(metadata.get("LicenseUrl")),
                author=_plain(metadata.get("Artist")), credit=_plain(metadata.get("Credit")),
                description=_plain(metadata.get("ImageDescription")),
                object_date=_plain(metadata.get("DateTimeOriginal")),
                mime=str(image_info.get("mime", "")), width=int(image_info.get("width", 0)),
                height=int(image_info.get("height", 0)),
                public_domain=("public domain" in norm(license_name) or norm(license_name).startswith("pd") or "cc0" in norm(license_name)),
            ))
            if len(candidates) >= limit:
                break
        return candidates


class MetProvider:
    name = "The Metropolitan Museum of Art"

    def search(self, query: str, limit: int) -> list[Candidate]:
        params = {"q": query, "isPublicDomain": "true", "hasImages": "true", "limit": str(min(limit * 5, 100))}
        result = _get_json("https://collectionapi.metmuseum.org/public/collection/v1.1/search?" + urlencode(params))
        object_ids = result.get("objectIDs") or []
        candidates: list[Candidate] = []
        for object_id in object_ids:
            if len(candidates) >= limit:
                break
            time.sleep(0.15)  # conservative museum API pacing
            record = _get_json(f"https://collectionapi.metmuseum.org/public/collection/v1/objects/{int(object_id)}")
            if record.get("isPublicDomain") is not True:
                continue
            image_url = record.get("primaryImage") or record.get("primaryImageSmall")
            if not image_url:
                continue
            candidates.append(Candidate(
                candidate_id=f"met:{int(object_id)}", provider=self.name,
                title=str(record.get("title") or f"The Met object {object_id}"),
                page_url=str(record.get("objectURL") or ""), image_url=str(image_url),
                license_name="CC0 1.0 (The Met Open Access)",
                license_url="https://www.metmuseum.org/policies/image-resources",
                author=str(record.get("artistDisplayName") or ""),
                credit=str(record.get("creditLine") or "The Metropolitan Museum of Art"),
                description=str(record.get("culture") or record.get("medium") or ""),
                object_date=str(record.get("objectDate") or ""), mime="image/jpeg",
                width=0, height=0, public_domain=True,
            ))
        return candidates


class ClevelandProvider:
    name = "Cleveland Museum of Art"

    def search(self, query: str, limit: int) -> list[Candidate]:
        params = {"q": query, "cc0": "1", "has_image": "1", "limit": str(min(limit * 5, 100))}
        result = _get_json("https://openaccess-api.clevelandart.org/api/artworks/?" + urlencode(params))
        candidates: list[Candidate] = []
        for record in result.get("data", []):
            if len(candidates) >= limit:
                break
            if record.get("share_license_status") != "CC0":
                continue
            images = record.get("images") or {}
            image_record = images.get("print") or images.get("web") or images.get("full") or {}
            image_url = image_record.get("url") if isinstance(image_record, dict) else image_record
            if not image_url:
                continue
            accession = str(record.get("accession_number") or record.get("id"))
            creators = record.get("creators") or []
            if isinstance(creators, list):
                author = "; ".join(str(item.get("description") or item.get("name") or "")
                                    for item in creators if isinstance(item, dict)).strip("; ")
            else:
                author = str(creators)
            dimensions = image_record if isinstance(image_record, dict) else {}
            candidates.append(Candidate(
                candidate_id=f"cleveland:{record.get('id', accession)}", provider=self.name,
                title=str(record.get("title") or f"Cleveland artwork {accession}"),
                page_url=str(record.get("url") or f"https://www.clevelandart.org/art/{accession}"),
                image_url=str(image_url), license_name="CC0 1.0 (Cleveland Museum Open Access)",
                license_url="https://www.clevelandart.org/open-access",
                author=author, credit=str(record.get("tombstone") or "Cleveland Museum of Art"),
                description=str(record.get("technique") or record.get("culture") or ""),
                object_date=str(record.get("creation_date") or record.get("creation_date_earliest") or ""),
                mime="image/jpeg", width=int(dimensions.get("width") or 0),
                height=int(dimensions.get("height") or 0), public_domain=True,
            ))
        return candidates



def _env_valor(nombre: str) -> str:
    import os as _os
    if _os.environ.get(nombre):
        return _os.environ[nombre]
    env_file = Path.home() / "workspace/.env-ayl"
    if env_file.exists():
        for linea in env_file.read_text(encoding="utf-8").splitlines():
            if linea.startswith(nombre + "="):
                return linea.split("=", 1)[1].strip().strip('"\'')
    return ""


class ArtInstituteChicagoProvider:
    name = "Art Institute of Chicago"

    def search(self, query: str, limit: int) -> list[Candidate]:
        params = {"q": query, "limit": str(min(limit * 5, 50)),
                  "fields": "id,title,image_id,is_public_domain,artist_title,date_display",
                  "query[term][is_public_domain]": "true"}
        result = _get_json("https://api.artic.edu/api/v1/artworks/search?" + urlencode(params))
        candidates = []
        for record in result.get("data", []):
            if len(candidates) >= limit:
                break
            if not record.get("is_public_domain") or not record.get("image_id"):
                continue
            candidates.append(Candidate(
                candidate_id=f"aic:{record['id']}", provider=self.name,
                title=str(record.get("title") or "AIC artwork"),
                page_url=f"https://www.artic.edu/artworks/{record['id']}",
                image_url=f"https://www.artic.edu/iiif/2/{record['image_id']}/full/1686,/0/default.jpg",
                license_name="CC0 1.0 (Art Institute of Chicago Open Access)",
                license_url="https://www.artic.edu/open-access",
                author=str(record.get("artist_title") or ""), credit="Art Institute of Chicago",
                description="", object_date=str(record.get("date_display") or ""),
                mime="image/jpeg", width=1686, height=0, public_domain=True))
        return candidates


class SmithsonianProvider:
    name = "Smithsonian Open Access"

    def search(self, query: str, limit: int) -> list[Candidate]:
        clave = _env_valor("SMITHSONIAN_API_KEY")
        if not clave:
            raise PreparationError("SMITHSONIAN_API_KEY no esta en env: hueco Smithsonian")
        params = {"q": f'{query} AND online_media_type:"Images"',
                  "rows": str(min(limit * 5, 50)), "api_key": clave}
        result = _get_json("https://api.si.edu/openaccess/api/v1.0/search?" + urlencode(params))
        candidates = []
        for row in result.get("response", {}).get("rows", []):
            if len(candidates) >= limit:
                break
            content = row.get("content", {})
            media = (content.get("descriptiveNonRepeating", {})
                     .get("online_media", {}).get("media", []))
            if not media:
                continue
            uso = str(media[0].get("usage", {}).get("access", ""))
            if uso and uso != "CC0":
                continue
            candidates.append(Candidate(
                candidate_id=f"smithsonian:{row.get('id', '')}", provider=self.name,
                title=str(row.get("title") or "Smithsonian object"),
                page_url=str(content.get("descriptiveNonRepeating", {}).get("record_link", "")),
                image_url=str(media[0].get("content", "")),
                license_name="CC0 1.0 (Smithsonian Open Access)",
                license_url="https://www.si.edu/openaccess",
                author="", credit=str(row.get("unitCode", "Smithsonian")),
                description="", object_date="", mime="image/jpeg",
                width=0, height=0, public_domain=True))
        return candidates


class RijksmuseumProvider:
    name = "Rijksmuseum"

    def search(self, query: str, limit: int) -> list[Candidate]:
        # Linked Art sin clave: busqueda por titulo + objeto JSON
        titulo = " ".join(query.split()[:3])
        params = {"title": titulo, "imageAvailable": "true"}
        result = _get_json("https://data.rijksmuseum.nl/search/collection?" + urlencode(params))
        candidates = []
        for item in result.get("orderedItems", []):
            if len(candidates) >= limit:
                break
            try:
                obj = _get_json(item["id"])
            except Exception:
                continue
            texto = json.dumps(obj)
            imagenes = re.findall(r"https://iiif\.micr\.io/[^\" ]+", texto)
            if not imagenes or "publicdomain" not in texto:
                continue
            nombres = [n.get("content", "") for n in obj.get("identified_by", [])
                       if n.get("type") == "Name"]
            candidates.append(Candidate(
                candidate_id=f"rijks:{item['id'].rsplit('/', 1)[-1]}", provider=self.name,
                title=nombres[0] if nombres else titulo,
                page_url=item["id"], image_url=imagenes[0],
                license_name="Public domain (Rijksmuseum)",
                license_url="https://creativecommons.org/publicdomain/mark/1.0/",
                author="", credit="Rijksmuseum", description="", object_date="",
                mime="image/jpeg", width=0, height=0, public_domain=True))
        return candidates


def build_asset_plan(script_text: str) -> dict[str, Any]:
    """Extract every distinct visual resource from VOZ/LLAMA calls."""
    try:
        from motor import parse_bloques
    except ImportError as error:  # pragma: no cover - exercised by CLI integration
        raise PreparationError("motor.py v6 debe estar junto a preparador.py") from error
    blocks = parse_bloques(script_text)
    resources: dict[str, dict[str, Any]] = {}
    for scene_index, block in enumerate(blocks):
        for call in block["llamadas"]:
            kind = call["tipo"]
            if kind not in {"personaje", "lugar", "objeto"}:
                continue
            name = call["nombre"].strip()
            key = slug(name)
            item = resources.setdefault(key, {
                "id": key, "nombre": name, "tipo": kind,
                "categoria_principal": "personaje" if kind == "personaje" else "objeto",
                "consulta": "", "requiere_transparencia": True,  # TODO recortado: personaje, lugar y objeto
                "escenas": [], "capas_requeridas": [],
            })
            if item["tipo"] != kind:
                raise PreparationError(f"recurso '{name}' aparece con tipos incompatibles: {item['tipo']} / {kind}")
            item["escenas"].append({
                "indice": scene_index, "segundo": float(block["inicio"]),
                "fin": block.get("fin"), "voz": block["voz"],
                "zona": call["zona"], "entrada": call["entra"],
            })
    if not resources:
        raise PreparationError("el guion no contiene llamadas visuales de personaje/lugar/objeto")

    consultas_historicas = {
        "juana": "Joanna of Castile portrait painting",
        "felipe": "Philip the Handsome portrait painting",
        "carlos": "Charles V Holy Roman Emperor Titian portrait",
        "castilla": "Castile castle Spain painting",
        "tordesillas": "Tordesillas Spain castle",
        "urraca": "Urraca of Leon portrait painting",
        "alfonso": "Alfonso the Battler portrait painting",
        "leon": "Leon castle Spain painting",
        "boabdil": "Boabdil portrait painting",
        "isabel": "Isabella of Castile portrait painting",
        "fernando": "Ferdinand of Aragon portrait painting",
        "granada": "Granada Alhambra painting",
        "alhambra": "Alhambra palace painting",
        "aixa": "Aixa mother of Boabdil portrait painting",
        "gelmirez": "Diego Gelmirez portrait painting",
        "santiago": "Santiago de Compostela cathedral painting",
        "lucena": "Lucena Spain castle painting",
        "ronda": "Ronda Spain painting",
        "malaga": "Malaga Spain castle painting",
        "zagal": "El Zagal Muhammad XIII portrait painting",
        "batallador": "Alfonso the Battler portrait painting",
        "alfonso-vi": "Alfonso VI of Leon portrait painting",
        "alfonso-vii": "Alfonso VII of Leon portrait painting",
        "galicia": "Galicia Spain medieval castle painting",
        "escudo": "coat of arms Leon Castile medieval shield painting",
        "corona": "medieval crown Spain museum gold crown",
        "bandera": "medieval banner Leon Castile standard painting",
    }
    for item in resources.values():
        voice_context = " ".join(dict.fromkeys(scene["voz"] for scene in item["escenas"]))[:180]
        if item["id"] in consultas_historicas:
            item["consulta"] = consultas_historicas[item["id"]]
            item["contexto_guion"] = voice_context
            item["criterio_visual"] = "identidad/lugar histórico exacto, estilo óleo/museo"
            continue
        item["contexto_guion"] = voice_context
        if item["tipo"] == "personaje":
            item["consulta"] = f"{item['nombre']} historical portrait painting"
            item["criterio_visual"] = "identidad/personaje histórico, figura completa, estilo óleo/museo"
        elif item["tipo"] == "lugar":
            item["consulta"] = f"{item['nombre']} medieval castle painting"
            item["criterio_visual"] = "arquitectura/paisaje histórico, no ilustración moderna"
        else:
            item["consulta"] = f"{item['nombre']} medieval historical object museum"
            item["criterio_visual"] = "objeto histórico exacto, periodo y contexto compatibles"
    return {"version": VERSION, "estado": "PLANIFICADO", "recursos": list(resources.values())}


def _image_info(payload: bytes) -> tuple[str, int, int, str]:
    if Image is None:
        raise PreparationError("Pillow no está instalado; ejecuta pip install Pillow")
    try:
        with Image.open(BytesIO(payload)) as image:
            image_format = str(image.format or "").upper()
            width, height = image.size
            image.verify()
    except Exception as error:
        raise PreparationError(f"archivo no es una imagen íntegra: {error}") from error
    if image_format not in ALLOWED_IMAGE_FORMATS:
        raise PreparationError(f"formato de imagen no permitido: {image_format}")
    if width * height > MAX_IMAGE_PIXELS:
        raise PreparationError(f"imagen excede {MAX_IMAGE_PIXELS:,} píxeles")
    if max(width, height) < MIN_LONG_EDGE or min(width, height) < MIN_SHORT_EDGE:
        raise PreparationError(f"resolución insuficiente: {width}x{height}")
    mime = Image.MIME.get(image_format, mimetypes.guess_type(f"x.{image_format.lower()}")[0] or "")
    return image_format, width, height, mime


def _candidate_filename(candidate: Candidate, extension: str) -> str:
    suffix = hashlib.sha256(candidate.candidate_id.encode("utf-8")).hexdigest()[:10]
    return f"{slug(candidate.title)}-{suffix}.{extension.lower()}"


def _contact_sheet(paths: list[Path], output: Path) -> None:
    if Image is None or not paths:
        return
    thumb_w, thumb_h, label_h, columns = 320, 300, 46, 2
    rows = math.ceil(len(paths) / columns)
    canvas = Image.new("RGB", (columns * thumb_w, rows * (thumb_h + label_h)), "#252525")
    draw = ImageDraw.Draw(canvas)
    for index, path in enumerate(paths):
        with Image.open(path) as opened:
            opened = ImageOps.exif_transpose(opened)
            if "A" in opened.getbands():
                background = Image.new("RGBA", opened.size, "#777777")
                opened = Image.alpha_composite(background, opened.convert("RGBA"))
            image = ImageOps.contain(opened.convert("RGB"), (thumb_w - 16, thumb_h - 16))
        x, y = (index % columns) * thumb_w, (index // columns) * (thumb_h + label_h)
        canvas.paste(image, (x + (thumb_w - image.width) // 2, y + (thumb_h - image.height) // 2))
        draw.text((x + 8, y + thumb_h + 4), path.name[:44], fill="white")
    output.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(output, format="JPEG", quality=88, optimize=True)


# Identidad exacta: el titulo debe nombrar al recurso correcto.
# Sin esto, el buscador del Met devuelve piezas prehispanicas, relojes
# y objetos que no tienen nada que ver con el personaje o lugar.
IDENTIDAD_EXACTA = {
    "juana": (["juana", "joanna of castile", "joanna the mad", "juana la loca"], ["de silva", "la belle"]),
    "felipe": (["philip the handsome", "felipe el hermoso", "philip i of castile", "felipe i"], ["philip iv", "philip ii", "philip neri", "saint philip"]),
    "carlos": (["charles v", "carlos v", "emperor charles", "karel v", "keizer karel"], ["charles i", "carlos i "]),
    "castilla": (["castile castle", "castilla castillo", "alcazar of segovia", "alcázar de segovia"], [".pdf", "record of spanish"]),
    "tordesillas": (["tordesillas"], []),
    "urraca": (["urraca"], []),
    "alfonso": (["alfonso the battler", "alfonso el batallador", "alfonso i of aragon"], []),
    "leon": (["leon castle", "león castillo", "castillo de leon"], []),
    "boabdil": (["boabdil", "abu abdallah", "muhammad xii"], []),
    "isabel": (["isabella of castile", "isabel de castilla", "isabel la catolica", "isabella i", "queen isabella"], ["isabella ii", "isabel ii"]),
    "fernando": (["ferdinand of aragon", "fernando de aragon", "fernando el catolico", "ferdinand ii", "ferdinand v"], ["ferdinand vii", "fernando vii", "ferdinand vi"]),
    "granada": (["granada"], [".pdf"]),
    "alhambra": (["alhambra"], [".pdf"]),
    "aixa": (["aixa", "aisha al-horra", "aisha bint"], []),
    "gelmirez": (["gelmirez", "diego gelmirez", "xelmirez"], []),
    "santiago": (["santiago de compostela", "santiago apostol",
                  "saint james the greater", "compostela"],
                 ["santiago de chile", "santiago de cuba", "antolinez",
                  "aartsbisschop", "archbishop of santiago"]),
    "lucena": (["lucena"], []),
    "ronda": (["ronda spain", "ronda malaga", "ronda andalusia",
               "ronda, spain", "puente nuevo ronda"], ["ronda rousey"]),
    "malaga": (["malaga"], []),
    "zagal": (["zagal", "muhammad xiii", "mohamed xiii"], []),
    "batallador": (["batallador", "alfonso the battler",
                    "alfonso i of aragon", "alfonso i de aragon"], []),
    "alfonso-vi": (["alfonso vi", "alfonso 6"], ["alfonso vii", "alfonso viii", "alfonso x", "portugal", "vintems", "reis", "coin"]),
    "alfonso-vii": (["alfonso vii", "alfonso 7"], ["alfonso vi ", "alfonso viii", "alfonso x"]),
    "galicia": (["galicia", "galicia spain", "santiago de compostela"], [".pdf"]),
    "escudo": (["escudo", "shield", "coat of arms", "arms of leon", "arms of castile"], ["cup", "saucer", "cholula", "porcelain", "plate"]),
    "corona": (["corona", "crown"], ["corona virus", "crown cap", "egypt", "horus", "half crown", "coin", "falcon"]),
}

# Sinonimos de objeto generico: identidad del objeto, no cualquier obra.
# Sin regla propia el titulo debe nombrar el id (o su sinonimo exacto de
# objeto); antes pasaba todo y entraba cualquier pieza del buscador.
SINONIMOS_OBJETO = {
    "escudo": ["escudo", "shield", "coat of arms", "arms of"],
    "espada": ["espada", "sword"],
    "corona": ["corona", "crown"],
    "trono": ["trono", "throne"],
    "bandera": ["bandera", "banner", "standard"],
    "estandarte": ["estandarte", "standard", "banner"],
    "castillo": ["castillo", "castle"],
    "llaves": ["llaves", "keys"],
    "llave": ["llave", "key"],
    "caballo": ["caballo", "horse"],
    "arco": ["arco", "bow", "arch"],
    "tributo": ["tributo", "tribute"],
}

def identidad_ok(recurso_id: str, titulo: str) -> bool:
    """Identidad estricta: el titulo nombra al recurso o se descarta.

    Con regla: acepta/rechaza de IDENTIDAD_EXACTA. Sin regla: el titulo
    debe contener el id/nombre normalizado (todos sus tokens) o el
    sinonimo exacto de objeto; nunca pasa todo."""
    titulo_norm = norm(titulo)
    regla = IDENTIDAD_EXACTA.get(recurso_id) or next(
        (IDENTIDAD_EXACTA[t] for t in re.split(r"[-_ ]+", norm(recurso_id))
         if t in IDENTIDAD_EXACTA), None)
    if regla is not None:
        acepta, rechaza = regla
        if any(malo in titulo_norm for malo in rechaza):
            return False
        return any(bueno in titulo_norm for bueno in acepta)
    rid = norm(recurso_id).replace("-", " ").replace("_", " ")
    tokens = [t for t in rid.split() if len(t) >= 3]
    if not tokens:
        return False
    palabras = set(re.findall(r"[a-z0-9]+", titulo_norm))
    if all(t in palabras for t in tokens):
        return True
    return any(sin in titulo_norm
               for sin in SINONIMOS_OBJETO.get(tokens[-1], []))

def search_candidates(
    script_path: str | Path,
    output_dir: str | Path,
    providers: list[SearchProvider] | None = None,
    downloader: Downloader = download_image,
    rounds: int = 2,
    candidates_per_round: int = MAX_CANDIDATES_PER_SOURCE_ROUND,
) -> dict[str, Any]:
    if rounds < 1 or rounds > MAX_SEARCH_ROUNDS:
        raise PreparationError(f"máximo {MAX_SEARCH_ROUNDS} rondas de búsqueda")
    script = Path(script_path).read_text(encoding="utf-8")
    plan = build_asset_plan(script)
    root = Path(output_dir).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    (root / "asset_plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    if providers is None:
        providers = [MetProvider(), ClevelandProvider(), ArtInstituteChicagoProvider(), SmithsonianProvider(), RijksmuseumProvider(), CommonsProvider()]  # museos antes que Commons; Europeana/Harvard sin clave en env: hueco declarado

    resource_records: dict[str, Any] = {}
    global_errors: list[str] = []
    for item in plan["recursos"]:
        folder = root / "assets" / "candidates" / item["id"]
        folder.mkdir(parents=True, exist_ok=True)
        seen: set[str] = set()
        candidates: list[dict[str, Any]] = []
        descartados: list[dict[str, Any]] = []
        image_paths: list[Path] = []
        queries = [item["consulta"], item["consulta"] + " museum public domain"]
        # Evidencia por recurso: cada llamada proveedor/ronda/consulta/
        # resultado queda en el manifest; sin esto no hay inventario.
        evidencia: list[dict[str, Any]] = []
        # Banco de aprobados primero: sin API, sin repetir quemados
        try:
            import banco as _banco
            _banco_antes = len(candidates)
            for entrada in _banco.buscar(item["nombre"], reel_actual=root.name):
                if entrada["quemado"]:
                    global_errors.append(f"{item['nombre']} / banco {entrada['sha256'][:10]}: quemado en {entrada['quemado_en']}, no se repite")
                    continue
                origen_banco = Path(__file__).parent / entrada["archivo"]
                if not origen_banco.exists():
                    continue
                destino = folder / origen_banco.name
                if not destino.exists():
                    destino.write_bytes(origen_banco.read_bytes())
                candidates.append({
                    "candidate_id": f"banco:{entrada['sha256'][:10]}", "provider": "Banco Kingdoms",
                    "title": entrada["obra"], "page_url": entrada["fuente_url"],
                    "image_url": entrada["fuente_url"], "license_name": entrada["licencia"],
                    "license_url": "", "author": entrada["autor"], "credit": entrada["autor"],
                    "description": "", "object_date": "", "mime": "image/jpeg",
                    "width": 0, "height": 0, "public_domain": True, "ronda": 0,
                    "archivo_local": str(destino.relative_to(root)),
                    "bytes": entrada["bytes"], "sha256": entrada["sha256"],
                    "descargado": True, "estado": "candidato_banco",
                    "origen": entrada.get("origen", "museo"),
                })
                image_paths.append(destino)
            evidencia.append({"proveedor": "Banco Kingdoms", "ronda": 0,
                              "consulta": item["nombre"], "resultado": "ok",
                              "candidatos_aceptados": len(candidates) - _banco_antes,
                              "error": None})
        except Exception as error:
            global_errors.append(f"{item['nombre']} / banco: {error}")
            evidencia.append({"proveedor": "Banco Kingdoms", "ronda": 0,
                              "consulta": item["nombre"], "resultado": "error",
                              "candidatos_aceptados": 0, "error": str(error)})
        for round_number in range(1, rounds + 1):
            for provider in providers:
                try:
                    found = provider.search(queries[round_number - 1], candidates_per_round)
                except Exception as error:
                    global_errors.append(f"{item['nombre']} / {provider.name} / ronda {round_number}: {error}")
                    evidencia.append({"proveedor": provider.name,
                                      "ronda": round_number,
                                      "consulta": queries[round_number - 1],
                                      "resultado": "error",
                                      "candidatos_devueltos": 0,
                                      "candidatos_aceptados": 0,
                                      "error": str(error)})
                    continue
                accepted_in_provider = 0
                descartados_identidad = 0
                for candidate in found:
                    def _descartar(motivo):
                        rec = asdict(candidate)
                        rec.update({"ronda": round_number, "estado": "descartado",
                                    "motivo_descarte": motivo,
                                    "identidad_ok": identidad_ok(item["id"], candidate.title)})
                        descartados.append(rec)
                    if candidate.candidate_id in seen:
                        _descartar("duplicado ya registrado en ronda/proveedor anterior")
                        continue
                    if not license_allowed(candidate.license_name):
                        _descartar(f"licencia no autorizada: {candidate.license_name or 'sin licencia'}")
                        continue
                    if not identidad_ok(item["id"], candidate.title):
                        descartados_identidad += 1
                        _descartar("identidad: titulo no nombra al recurso exacto")
                        global_errors.append(f"{item['nombre']} / {candidate.candidate_id}: descartado por identidad, titulo no nombra al recurso: {candidate.title[:80]}")
                        continue
                    if not candidate.page_url or not candidate.image_url:
                        _descartar("sin URL de origen o de imagen verificable")
                        continue
                    seen.add(candidate.candidate_id)
                    try:
                        payload, response_mime = downloader(candidate.image_url)
                        _sha = hashlib.sha256(payload).hexdigest()
                        try:
                            import banco as _banco
                            _quemado = _banco.sha_quemado(_sha, reel_actual=root.name)
                        except Exception:
                            _quemado = []
                        if _quemado:
                            _descartar(f"sha quemado en {_quemado}, no se repite")
                            global_errors.append(f"{item['nombre']} / {candidate.candidate_id}: sha quemado en {_quemado}, no se repite")
                            continue
                        image_format, width, height, verified_mime = _image_info(payload)
                        filename = _candidate_filename(candidate, image_format)
                        local_path = folder / filename
                        local_path.write_bytes(payload)
                        record = asdict(candidate)
                        record.update({
                            "ronda": round_number, "archivo_local": str(local_path.relative_to(root)),
                            "bytes": len(payload), "sha256": hashlib.sha256(payload).hexdigest(),
                            "mime_real": verified_mime, "mime_respuesta": response_mime,
                            "formato": image_format, "width_real": width, "height_real": height,
                            "descargado": True, "estado": "candidato_descargado",
                            "identidad_ok": True,
                            "motivo_aceptacion": "identidad exacta en titulo, licencia autorizada, descarga y SHA verificados; pendiente QA visual Muse 8+",
                        })
                        candidates.append(record)
                        image_paths.append(local_path)
                        accepted_in_provider += 1
                        if accepted_in_provider >= candidates_per_round:
                            break
                    except Exception as error:
                        _descartar(f"descarga/verificacion fallida: {error}")
                        global_errors.append(f"{item['nombre']} / {candidate.candidate_id}: {error}")
                        if "429" in str(error):
                            global_errors.append(f"{item['nombre']} / {provider.name}: detenido por HTTP 429")
                            break
                evidencia.append({"proveedor": provider.name,
                                  "ronda": round_number,
                                  "consulta": queries[round_number - 1],
                                  "resultado": "ok",
                                  "candidatos_devueltos": len(found),
                                  "candidatos_aceptados": accepted_in_provider,
                                  "descartados_identidad": descartados_identidad,
                                  "error": None})
        sheet = root / "contact_sheets" / f"{item['id']}.jpg"
        _contact_sheet(image_paths, sheet)
        resource_records[item["id"]] = {
            "recurso": item, "candidatos": candidates,
            "descartados": descartados,
            "evidencia_busqueda": evidencia,
            "busqueda": {"evidencia": evidencia, "rondas": rounds,
                         "proveedores": [p.name for p in providers]},
            "contact_sheet": str(sheet.relative_to(root)) if image_paths else None,
            "estado": "candidatos_disponibles" if candidates else "SIN_CANDIDATOS_VALIDOS",
            "fallback_requerido": not bool(candidates),
            "siguiente_accion": ("Muse: revisar hoja de contacto y elegir candidato" if candidates else
                                 "Sin pintura exacta tras rondas: fallback Google Flow o HF, el de mejor calidad, declarado generado (origen flow_declarado/hf_declarado, QA visual 8+), nunca museo"),
        }

    manifest = {
        "version": VERSION, "estado": "CANDIDATOS_LISTOS" if all(x["candidatos"] for x in resource_records.values()) else "BLOQUEADO",
        "output_root": str(root), "recursos": resource_records, "errores": global_errors,
        "rondas_ejecutadas": rounds, "fuentes": [provider.name for provider in providers],
        "proveedores_no_disponibles": [
            {"proveedor": "Europeana", "motivo": "sin clave en env de VM, no llamado"},
            {"proveedor": "Harvard Art Museums", "motivo": "sin clave en env de VM, no llamado"},
            {"proveedor": "Prado/Congreso/ayuntamientos/San Fernando/Google Arts",
             "motivo": "sin API ni allowlist de descarga en preparador; solo via Commons cuando la obra esta alli"},
        ],
    }
    manifest_path = root / "asset_candidates.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def _load_json(path: str | Path) -> dict[str, Any]:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise PreparationError(f"JSON debe contener un objeto: {path}")
    return payload


def _evidencia_de(recurso: dict) -> list:
    for campo in ("evidencia_busqueda", "evidencia"):
        if isinstance(recurso.get(campo), list) and recurso[campo]:
            return recurso[campo]
    busqueda = recurso.get("busqueda")
    if isinstance(busqueda, list) and busqueda:
        return busqueda
    if isinstance(busqueda, dict):
        for campo in ("evidencia", "evidencia_busqueda", "llamadas"):
            if isinstance(busqueda.get(campo), list) and busqueda[campo]:
                return busqueda[campo]
    return []


def _fallback_declarado(recurso: dict) -> bool:
    """Fallback Flow/HF declarado explicito, nunca disfrazado de museo."""
    estilo = oleo_estricto.estilo_de(recurso)
    contrato = recurso.get("visual_contract") or {}
    if recurso.get("fallback_declarado") is True and estilo in (
            "flow_declarado", "hf_declarado", "generado_declarado"):
        return True
    fallback = recurso.get("fallback")
    if isinstance(fallback, dict) and oleo_estricto.estilo_de(fallback) in (
            "flow_declarado", "hf_declarado", "generado_declarado"):
        return True
    return bool(estilo in ("flow_declarado", "hf_declarado",
                           "generado_declarado")
                and (recurso.get("generation_declared")
                     or contrato.get("generation_declared")))


def validar_evidencia_busqueda(datos, base=None) -> list[str]:
    """Bloquea inventario/manifest sin evidencia de busqueda.

    Cada recurso exige evidencia por proveedor (proveedor/ronda/
    consulta/resultado) en asset_candidates, o fallback Flow/HF
    declarado. Un inventario manual COMPLETE sin asset_candidates ni
    evidencia no pasa: es el bypass que dejo pasar Boabdil/Urraca."""
    errores: list[str] = []
    if isinstance(datos, (str, Path)):
        ruta = Path(datos)
        if not ruta.is_file():
            return [f"evidencia busqueda: no existe {ruta}"]
        base = base or ruta.parent
        datos = _load_json(ruta)
    if not isinstance(datos, dict):
        return ["evidencia busqueda: datos no son objeto JSON"]
    base = Path(base) if base else (
        Path(datos["output_root"]) if datos.get("output_root") else None)
    # Referencia a manifest asset_candidates: se carga y se valida.
    ref = next((datos[c] for c in ("asset_candidates", "manifest_ref",
                                    "manifest", "asset_candidates_ref")
                if datos.get(c)), None)
    evidencia_manifest: dict[str, list] = {}
    if isinstance(ref, dict):
        errores += validar_evidencia_busqueda(ref, base)
        for clave, rec in (ref.get("recursos") or {}).items():
            if isinstance(rec, dict):
                evidencia_manifest[clave] = _evidencia_de(rec)
    elif isinstance(ref, str):
        ruta_ref = Path(ref)
        if not ruta_ref.is_absolute() and base:
            ruta_ref = base / ruta_ref
        if not ruta_ref.is_file():
            errores.append(f"evidencia busqueda: asset_candidates "
                           f"referenciado no existe: {ref}")
        else:
            manifest = _load_json(ruta_ref)
            errores += validar_evidencia_busqueda(manifest, ruta_ref.parent)
            for clave, rec in (manifest.get("recursos") or {}).items():
                if isinstance(rec, dict):
                    evidencia_manifest[clave] = _evidencia_de(rec)
    recursos = datos.get("recursos") or datos.get("resources")
    if not isinstance(recursos, dict) or not recursos:
        # Manifest ya validado por referencia sin recursos propios: ok
        # solo si la referencia traia evidencia; si no, hueco declarado.
        if not evidencia_manifest:
            errores.append("evidencia busqueda: sin recursos ni "
                           "asset_candidates con evidencia")
        return errores
    for clave, rec in recursos.items():
        if not isinstance(rec, dict):
            errores.append(f"{clave}: recurso invalido sin evidencia")
            continue
        nombre = (rec.get("nombre")
                  or (rec.get("recurso") or {}).get("nombre") or clave)
        evidencia = _evidencia_de(rec) or evidencia_manifest.get(clave, [])
        if not evidencia:
            if _fallback_declarado(rec):
                continue
            errores.append(
                f"{nombre}: sin evidencia de busqueda por proveedor "
                "(asset_candidates) ni fallback Flow/HF declarado; "
                "inventario manual COMPLETE bloqueado")
            continue
        rondas_evidencia = {l.get("ronda") for l in evidencia
                            if isinstance(l, dict)}
        if not {1, 2}.issubset(rondas_evidencia) and not _fallback_declarado(rec):
            errores.append(
                f"{nombre}: busqueda exige minimo 2 rondas por proveedor "
                f"o bloqueo justificado; rondas en evidencia: "
                f"{sorted(r for r in rondas_evidencia if r is not None)}")
        for llamada in evidencia:
            if not isinstance(llamada, dict) or not (
                    (llamada.get("proveedor") or llamada.get("provider"))
                    and llamada.get("ronda") is not None
                    and (llamada.get("consulta") or llamada.get("query"))
                    and (llamada.get("resultado") or llamada.get("estado")
                         or llamada.get("error"))):
                errores.append(
                    f"{nombre}: evidencia incompleta, exige proveedor/"
                    f"ronda/consulta/resultado: {llamada!r}")
                break
    return errores


_REMBG_SESSION: Any = None


def _rembg_segment(payload: bytes) -> bytes:
    global _REMBG_SESSION
    try:
        from rembg import new_session, remove
    except ImportError as error:
        raise PreparationError("rembg no está instalado; no se puede crear recorte transparente. Instala requirements-preparador.txt") from error
    if _REMBG_SESSION is None:
        _REMBG_SESSION = new_session("u2net")
    result = remove(payload, session=_REMBG_SESSION)
    if not isinstance(result, bytes):
        if Image is None:
            raise PreparationError("Pillow no está instalado")
        buffer = BytesIO()
        result.save(buffer, format="PNG")
        result = buffer.getvalue()
    # Retratos oscuros (ej. Boabdil): u2net pierde al sujeto (<3%).
    # Reintento con segmentador humano antes de declarar bloqueo.
    try:
        with Image.open(BytesIO(result)) as image:
            alpha = image.convert("RGBA").getchannel("A")
            subject = sum(1 for value in alpha.getdata() if value == 255)
            ratio = subject / max(1, alpha.width * alpha.height)
    except Exception:
        ratio = 1.0
    if ratio < 0.03:
        retry = remove(payload, session=new_session("u2net_human_seg"))
        if not isinstance(retry, bytes):
            buffer = BytesIO()
            retry.save(buffer, format="PNG")
            retry = buffer.getvalue()
        return retry
    return result


def _validate_rgba_cutout(payload: bytes) -> tuple[int, int, float]:
    if Image is None:
        raise PreparationError("Pillow no está instalado")
    try:
        with Image.open(BytesIO(payload)) as image:
            rgba = image.convert("RGBA")
            width, height = rgba.size
            alpha = rgba.getchannel("A")
            minimum, maximum = alpha.getextrema()
            if minimum == 255:
                raise PreparationError("el recorte no tiene transparencia real (alfa totalmente opaco)")
            if maximum == 0:
                raise PreparationError("el recorte quedó completamente transparente")
            bbox = alpha.getbbox()
            if bbox is None:
                raise PreparationError("máscara alfa vacía")
            histogram = alpha.histogram()
            transparent_ratio = sum(histogram[:255]) / (width * height)
            opaque_ratio = histogram[255] / (width * height)
            visible_ratio = (bbox[2] - bbox[0]) * (bbox[3] - bbox[1]) / (width * height)
            if transparent_ratio < 0.001:
                raise PreparationError("la transparencia cubre menos del 0.1%; posible falsa máscara")
            if opaque_ratio < 0.03 or visible_ratio < 0.03:
                raise PreparationError("el sujeto ocupa menos del 3% del recorte")
            if max(width, height) < MIN_LONG_EDGE or min(width, height) < MIN_SHORT_EDGE:
                raise PreparationError(f"recorte de resolución insuficiente: {width}x{height}")
            return width, height, transparent_ratio
    except PreparationError:
        raise
    except Exception as error:
        raise PreparationError(f"recorte PNG inválido: {error}") from error


def _extract_masked_layer(base_bytes: bytes, mask_path: Path, output_path: Path) -> dict[str, Any]:
    if Image is None or ImageChops is None:
        raise PreparationError("Pillow no está instalado")
    with Image.open(BytesIO(base_bytes)) as base_image, Image.open(mask_path) as mask_image:
        base = base_image.convert("RGBA")
        if "A" in mask_image.getbands():
            mask_luminance = mask_image.convert("L")
            mask = ImageChops.multiply(mask_luminance, mask_image.getchannel("A"))
        else:
            mask = mask_image.convert("L")
        if mask.size != base.size:
            raise PreparationError(f"máscara {mask_path} mide {mask.size}, esperaba {base.size}")
        if mask.getbbox() is None:
            raise PreparationError(f"máscara vacía: {mask_path}")
        alpha = ImageChops.multiply(base.getchannel("A"), mask)
        layer = base.copy()
        layer.putalpha(alpha)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        layer.save(output_path, format="PNG", optimize=True)
        return {"archivo": str(output_path), "bytes": output_path.stat().st_size,
                "sha256": hashlib.sha256(output_path.read_bytes()).hexdigest(),
                "dimensiones": [layer.width, layer.height], "bbox": list(mask.getbbox())}



def _urraca_meta(cutout_path, original_path):
    """Base Urraca: clase cuerpo/busto, recorte impecable, fondo nitido."""
    try:
        import urraca as _u
        meta = {}
        if cutout_path:
            meta["clasificacion"] = _u.clasificar_recorte(cutout_path)
            meta["impecable"] = _u.recorte_impecable(cutout_path)
        with Image.open(original_path) as im:
            meta["fondo"] = _u.fondo_ok(im.width, im.height)
        return meta
    except Exception as error:  # nunca maquillar: hueco declarado
        return {"error": str(error)}


def prepare_selected(
    manifest_path: str | Path,
    selection_path: str | Path,
    layers_path: str | Path | None = None,
    segmenter: Segmenter = _rembg_segment,
) -> dict[str, Any]:
    manifest = _load_json(manifest_path)
    selection = _load_json(selection_path)
    layer_spec = _load_json(layers_path) if layers_path else {"resources": {}}
    root = Path(manifest["output_root"]).resolve()
    resources_out: dict[str, Any] = {}
    errors: list[str] = []
    selected = selection.get("resources", {})
    layer_resources = layer_spec.get("resources", {})

    for key, entry in manifest.get("recursos", {}).items():
        item = entry["recurso"]
        decision = selected.get(key)
        if not isinstance(decision, dict):
            errors.append(f"{item['nombre']}: falta selección visual en selection.json")
            continue
        score = decision.get("source_score")
        if decision.get("approved") is not True or not isinstance(score, (int, float)) or score < 8 or score > 10:
            errors.append(f"{item['nombre']}: fuente no aprobada o QA menor que 8/10")
            continue
        if decision.get("subject_match") is not True or decision.get("style_match") is not True:
            errors.append(f"{item['nombre']}: no se confirmó identidad/estilo histórico")
            continue
        estilo = decision.get("estilo") or decision.get("origen")
        oleo_err = oleo_estricto.validar_recurso(
            item['nombre'], {"estilo": estilo, "qa_visual": score})
        if oleo_err:
            errors += oleo_err
            continue
        candidate_id = decision.get("candidate_id")
        candidate = next((c for c in entry["candidatos"] if c["candidate_id"] == candidate_id), None)
        if candidate is None:
            errors.append(f"{item['nombre']}: candidate_id no existe o no fue descargado")
            continue
        if not license_allowed(candidate.get("license_name", "")):
            errors.append(f"{item['nombre']}: licencia no autorizada")
            continue
        source_path = root / candidate["archivo_local"]
        if not source_path.is_file() or source_path.stat().st_size != candidate["bytes"]:
            errors.append(f"{item['nombre']}: archivo candidato ausente o bytes cambiaron")
            continue
        if hashlib.sha256(source_path.read_bytes()).hexdigest() != candidate["sha256"]:
            errors.append(f"{item['nombre']}: SHA-256 del candidato no coincide")
            continue

        extension = source_path.suffix.lower() or ".img"
        original_path = root / "assets" / "originals" / f"{key}{extension}"
        original_path.parent.mkdir(parents=True, exist_ok=True)
        original_path.write_bytes(source_path.read_bytes())
        transparent_required = True  # regla dura: todo impecable y todo recortado
        cutout_path: Path | None = None
        cutout_bytes: bytes | None = None
        alpha_ratio: float | None = None
        review_image_paths: list[Path] = []
        try:
            if transparent_required:
                cutout_bytes = segmenter(original_path.read_bytes())
                width, height, alpha_ratio = _validate_rgba_cutout(cutout_bytes)
                cutout_path = root / "assets" / "cutouts" / f"{key}.png"
                cutout_path.parent.mkdir(parents=True, exist_ok=True)
                cutout_path.write_bytes(cutout_bytes)
                _imp = _urraca_meta(cutout_path, original_path).get("impecable", {})
                if _imp and not _imp.get("impecable", True):
                    raise PreparationError(
                        "recorte no impecable, cambiar obra o Flow/HF declarado: "
                        + "; ".join(_imp.get("errores", [])))
            else:
                with Image.open(original_path) as opened:
                    rgba = opened.convert("RGBA")
                    buffer = BytesIO()
                    rgba.save(buffer, format="PNG", optimize=True)
                    cutout_bytes = buffer.getvalue()
                width, height, alpha_ratio = rgba.size[0], rgba.size[1], 0.0
                cutout_path = None

            requested_layers = layer_resources.get(key, [])
            layers: list[dict[str, Any]] = []
            layer_base = cutout_bytes
            review_image_paths.append(cutout_path or original_path)
            for requested_layer in requested_layers:
                layer_name = str(requested_layer.get("name", "")).strip()
                mask_value = requested_layer.get("mask_path")
                if not layer_name or not mask_value:
                    if requested_layer.get("required", True):
                        raise PreparationError(f"capa requerida sin nombre/máscara para {item['nombre']}")
                    continue
                mask_path = (root / str(mask_value)).resolve()
                if not mask_path.is_file():
                    if requested_layer.get("required", True):
                        raise PreparationError(f"falta máscara de capa '{layer_name}': {mask_path}")
                    continue
                layer_output = root / "assets" / "layers" / key / f"{slug(layer_name)}.png"
                layer_meta = _extract_masked_layer(layer_base, mask_path, layer_output)
                layer_meta.update({"nombre": layer_name, "requerida": bool(requested_layer.get("required", True)),
                                   "mask_path": str(mask_path.relative_to(root)) if mask_path.is_relative_to(root) else str(mask_path)})
                layers.append(layer_meta)
                review_image_paths.append(layer_output)

            prepared_sheet = root / "contact_sheets" / f"prepared-{key}.jpg"
            _contact_sheet(review_image_paths, prepared_sheet)
            qa_template = {
                "candidate_id": candidate_id, "source_score": float(score),
                "final_score": None, "asset_integrity": None,
                "cutout_integrity": None if cutout_path else "not_applicable",
                "no_white_halo": None if cutout_path else "not_applicable",
                "identity_consistency": None, "notes": "",
            }
            resources_out[key] = {
                "recurso": item, "seleccion": decision, "candidate": candidate,
                "original_path": str(original_path.relative_to(root)),
                "original_bytes": original_path.stat().st_size,
                "original_sha256": hashlib.sha256(original_path.read_bytes()).hexdigest(),
                "cutout_path": str(cutout_path.relative_to(root)) if cutout_path else None,
                "cutout_bytes": cutout_path.stat().st_size if cutout_path else None,
                "cutout_sha256": hashlib.sha256(cutout_path.read_bytes()).hexdigest() if cutout_path else None,
                "dimensions": [width, height], "alpha_transparency_ratio": alpha_ratio,
                "urraca": _urraca_meta(cutout_path, original_path),
                "review_contact_sheet": str(prepared_sheet.relative_to(root)),
                "layers": layers, "qa_template": qa_template,
                "estilo": oleo_estricto.estilo_de({"estilo": estilo}),
                "origen": oleo_estricto.estilo_de({"estilo": estilo}),
                "busqueda": entry.get("busqueda") or {
                    "evidencia": entry.get("evidencia_busqueda", [])},
                "evidencia_busqueda": entry.get("evidencia_busqueda", []),
                "estado": "PENDIENTE_QA_VISUAL_FINAL",
            }
        except Exception as error:
            errors.append(f"{item['nombre']}: preparación/recorte bloqueado: {error}")

    review = {
        "version": VERSION, "estado": "LISTO_PARA_QA" if not errors and len(resources_out) == len(manifest.get("recursos", {})) else "BLOQUEADO",
        "output_root": str(root), "recursos": resources_out, "errores": errors,
        "asset_candidates": str(Path(manifest_path).resolve()),
        "instruccion": "Muse debe revisar activos/recortes/capas, completar final_score (8-10), asset_integrity=true, identity_consistency=true; si hay cutout, cutout_integrity=true y no_white_halo=true; añadir notes antes de approve.",
    }
    (root / "cutout_review.json").write_text(json.dumps(review, ensure_ascii=False, indent=2), encoding="utf-8")
    qa_template = {"resources": {key: record["qa_template"] for key, record in resources_out.items()}}
    (root / "qa_assets.template.json").write_text(json.dumps(qa_template, ensure_ascii=False, indent=2), encoding="utf-8")
    return review


def approve_inventory(review_path: str | Path, qa_path: str | Path) -> dict[str, Any]:
    review = _load_json(review_path)
    qa = _load_json(qa_path)
    root = Path(review["output_root"]).resolve()
    qa_resources = qa.get("resources", {})
    errors = list(review.get("errores", []))
    final_resources: dict[str, Any] = {}

    if review.get("estado") != "LISTO_PARA_QA":
        errors.append("preparación previa no está LISTO_PARA_QA")
    # Con manifest ref o campo busqueda, la evidencia es obligatoria:
    # sin llamadas proveedor/ronda/consulta/resultado no hay COMPLETE.
    # Adquisicion obligatoria: sin evidencia 2 rondas no hay COMPLETE,
    # aunque el inventario venga manual sin manifest.
    errors += validar_evidencia_busqueda(review, base=root)

    for key, record in review.get("recursos", {}).items():
        result = qa_resources.get(key)
        if not isinstance(result, dict):
            errors.append(f"{record['recurso']['nombre']}: falta QA visual final")
            continue
        source_score = record.get("qa_template", {}).get("source_score")
        if not isinstance(source_score, (int, float)) or source_score < 8 or source_score > 10:
            errors.append(f"{record['recurso']['nombre']}: QA de fuente debe ser 8–10/10")
        _cand_titulo = norm(record.get("candidate", {}).get("title", ""))
        if record["recurso"].get("tipo") == "personaje" and any(
                t in _cand_titulo for t in ("escudo", "shield", "coat of arms")) \
                and norm(record["recurso"]["nombre"]) not in _cand_titulo:
            errors.append(f"{record['recurso']['nombre']}: prohibido sustituir personaje historico por escudo/objeto")
        if not license_allowed(record.get("candidate", {}).get("license_name", "")):
            errors.append(f"{record['recurso']['nombre']}: licencia no autorizada en aprobación final")
        errors += oleo_estricto.validar_recurso(
            record['recurso']['nombre'],
            {"estilo": record.get("estilo") or record.get("origen"),
             "qa_visual": record.get("qa_template", {}).get("source_score", 0)})
        score = result.get("final_score")
        if not isinstance(score, (int, float)) or score < 8 or score > 10:
            errors.append(f"{record['recurso']['nombre']}: QA final debe ser 8–10/10")
        for check in ("asset_integrity", "identity_consistency"):
            if result.get(check) is not True:
                errors.append(f"{record['recurso']['nombre']}: QA '{check}' no aprobado")
        if record.get("cutout_path"):
            for check in ("cutout_integrity", "no_white_halo"):
                if result.get(check) is not True:
                    errors.append(f"{record['recurso']['nombre']}: QA '{check}' no aprobado")
        if not str(result.get("notes", "")).strip():
            errors.append(f"{record['recurso']['nombre']}: QA sin observaciones")
        for path_key, expected_bytes_key, expected_hash_key in (
            ("original_path", "original_bytes", "original_sha256"),
            ("cutout_path", "cutout_bytes", "cutout_sha256"),
        ):
            relative = record.get(path_key)
            if relative:
                path = root / relative
                if not path.is_file() or path.stat().st_size <= 0:
                    errors.append(f"{record['recurso']['nombre']}: falta {path_key}: {path}")
                else:
                    file_bytes = path.read_bytes()
                    if len(file_bytes) != record.get(expected_bytes_key):
                        errors.append(f"{record['recurso']['nombre']}: bytes alterados en {path_key}")
                    if hashlib.sha256(file_bytes).hexdigest() != record.get(expected_hash_key):
                        errors.append(f"{record['recurso']['nombre']}: SHA-256 alterado en {path_key}")
                    if path_key == "cutout_path":
                        try:
                            cutout_width, cutout_height, _ = _validate_rgba_cutout(file_bytes)
                            if [cutout_width, cutout_height] != record.get("dimensions"):
                                errors.append(f"{record['recurso']['nombre']}: dimensiones del recorte cambiaron")
                        except PreparationError as error:
                            errors.append(f"{record['recurso']['nombre']}: recorte inválido en aprobación: {error}")
        for layer in record.get("layers", []):
            layer_path = root / layer["archivo"]
            if not layer_path.is_file() or layer_path.stat().st_size <= 0:
                errors.append(f"{record['recurso']['nombre']}: capa incompleta {layer['nombre']}")
            else:
                layer_bytes = layer_path.read_bytes()
                if len(layer_bytes) != layer.get("bytes") or hashlib.sha256(layer_bytes).hexdigest() != layer.get("sha256"):
                    errors.append(f"{record['recurso']['nombre']}: bytes/SHA-256 alterados en capa {layer['nombre']}")
        final_resources[key] = {
            "nombre": record["recurso"]["nombre"], "tipo": record["recurso"]["tipo"],
            "categoria_principal": record["recurso"]["categoria_principal"],
            "asset": record["cutout_path"] or record["original_path"],
            "original": record["original_path"], "bytes": record["cutout_bytes"] or record["original_bytes"],
            "sha256": record["cutout_sha256"] or record["original_sha256"],
            "ancho": record["dimensions"][0], "alto": record["dimensions"][1],
            "alpha": bool(record["cutout_path"]), "fuente": record["candidate"]["provider"],
            "source_url": record["candidate"]["page_url"],
            "image_url": record["candidate"]["image_url"],
            "licencia": record["candidate"]["license_name"],
            "license_url": record["candidate"]["license_url"],
            "autor": record["candidate"]["author"], "credit": record["candidate"]["credit"],
            "fecha_consulta_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "escenas": record["recurso"]["escenas"], "capas": record["layers"],
            "busqueda": record.get("busqueda"),
            "evidencia_busqueda": record.get("evidencia_busqueda", []),
            "qa": {**record["qa_template"], **result}, "estado": "listo",
            "estilo": record.get("estilo"), "origen": record.get("origen"),
            # visual_contract oleo estricto: procedencia + revision Muse
            # por SHA. Si decision no trae medium/style_score>=9, el
            # render bloquea hasta re-revisar; no se maquilla.
            "visual_contract": {
                "render_style": "historical_oil",
                "source_kind": {
                    "oleo_museo": "museum_oil",
                    "pintura_historica": "historical_painting",
                    "representacion_epoca": "period_representation",
                    "flow_declarado": "google_flow_oil",
                    "hf_declarado": "hf_oil",
                }.get(record.get("estilo"), record.get("estilo")),
                "medium": record.get("seleccion", {}).get("medium", ""),
                "source_url": record["candidate"].get("page_url", ""),
                "rights_status": "verified" if license_allowed(
                    record["candidate"].get("license_name", "")) else "unverified",
                "vector_art": False, "modern_photo": False,
                "digital_flat": False, "cgi_3d": False,
                "style_score": record.get("seleccion", {}).get("style_score"),
                "reviewer": "Muse" if record.get("seleccion", {}).get(
                    "style_score") else "",
                "reviewed_asset_sha256": record.get("cutout_sha256")
                    or record.get("original_sha256"),
                "provider": record.get("seleccion", {}).get("provider", ""),
                "prompt_sha256": record.get("seleccion", {}).get(
                    "prompt_sha256", ""),
                "generation_declared": bool(record.get("seleccion", {}).get(
                    "generation_declared")),
            },
        }

    complete = not errors and len(final_resources) == len(review.get("recursos", {}))
    if not complete:
        final_resources = {}  # v6 motor then sees all assets missing and fails closed
    inventory = {
        "version": VERSION, "status": "COMPLETE" if complete else "BLOCKED",
        "ready_for_timeline": complete, "output_root": str(root),
        "asset_candidates": review.get("asset_candidates"),
        "resources": final_resources, "errors": errors,
    }
    target = root / "inventory.json"
    target.write_text(json.dumps(inventory, ensure_ascii=False, indent=2), encoding="utf-8")
    return inventory


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Kingdoms per-video asset preparer for Muse")
    commands = parser.add_subparsers(dest="command", required=True)
    search_cmd = commands.add_parser("search", help="parse script, search museums/Commons and download candidates")
    search_cmd.add_argument("guion")
    search_cmd.add_argument("--output-dir", required=True)
    search_cmd.add_argument("--rounds", type=int, default=2, choices=(1, 2))
    search_cmd.add_argument("--candidates-per-source-round", type=int, default=4)

    prep_cmd = commands.add_parser("prepare", help="select candidates, make transparent cutouts and requested layers")
    prep_cmd.add_argument("asset_candidates")
    prep_cmd.add_argument("selection_json")
    prep_cmd.add_argument("--layers-json")

    approve_cmd = commands.add_parser("approve", help="require final visual QA and write inventory.json")
    approve_cmd.add_argument("cutout_review")
    approve_cmd.add_argument("qa_json")

    args = parser.parse_args(argv)
    try:
        if Image is None:
            raise PreparationError("Pillow no está instalado; ejecuta pip install Pillow")
        if args.command == "search":
            result = search_candidates(args.guion, args.output_dir, rounds=args.rounds,
                                       candidates_per_round=args.candidates_per_source_round)
        elif args.command == "prepare":
            result = prepare_selected(args.asset_candidates, args.selection_json, args.layers_json)
        else:
            result = approve_inventory(args.cutout_review, args.qa_json)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get("estado") not in {"BLOQUEADO", "SIN_CANDIDATOS_VALIDOS"} and result.get("status") != "BLOCKED" else 2
    except (OSError, json.JSONDecodeError, PreparationError, ValueError, KeyError) as error:
        print(json.dumps({"ok": False, "status": "BLOCKED", "errors": [str(error)]}, ensure_ascii=False, indent=2))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
