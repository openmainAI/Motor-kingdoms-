#!/usr/bin/env python3
"""Kingdoms scene motor v6.

Converts VOZ/LLAMA scripts into a validated, deterministic scene timeline.
This module deliberately does not download assets or render video: it refuses
production timelines until required local assets and the final audio duration
have been verified. Those are explicit integration boundaries, not fake success.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any

VERSION = "6.0.0"
CANVAS_WIDTH = 1080
CANVAS_HEIGHT = 1920

# Existing visual types are retained for compatibility with v5.
# Main content classes remain personaje and objeto; lugar is a background-plane
# subtype and effects/background/title remain composition primitives.
TIPO: dict[str, tuple[int, int, int]] = {
    "personaje": (3, 1344, 620),  # protagonista 70% alto, base Urraca
    "lugar": (1, 700, 1400),
    "objeto": (4, 350, 520),
    "efecto": (5, 500, 1080),
    "fondo": (0, 1920, 1080),
    "titulo": (6, 120, 980),
}
ZONA_X = {
    "centro": 280,
    "izquierda": 40,
    "derecha": 600,
    "fondo-izquierda": -70,
    "fondo-derecha": 510,
    "arriba": 400,
    "completo": 0,
}
ZONA_LUGAR = {
    "izquierda": "fondo-izquierda",
    "derecha": "fondo-derecha",
    "centro": "fondo-derecha",
}
CANCELADOS = {"dos-coronas", "coronas", "anillo", "pamplona"}
ZONAS_OK = set(ZONA_X) | {"fondo"}
ENTRA_OK = {
    "crece", "avanza", "castillo-gloria", "desplaza", "bajan-brillo",
    "cae", "brilla", "polvo", "luz", "golpe", "oscurece", "aclara",
    "estampa", "entra", "aparece",
}
SALE_OK = {"sale", "queda", "desvanece", None}
ASSET_TYPES = {"personaje", "lugar", "objeto"}
REGISTRY_FIELDS = {"asset", "fuente", "origen", "alias", "alto", "ancho", "estado"}
HEADER_RE = re.compile(r'^\[(?P<inicio>\d+(?:\.\d+)?)\]\s*VOZ:\s*"(?P<voz>.+)"\s*$')
CALL_RE = re.compile(r"^LLAMA\s+(?P<tipo>[\w-]+):(?P<resto>.+?)\s*$", re.IGNORECASE)
ATTR_START_RE = re.compile(r"\s+(?:zona|entra|reaccion|sale)=", re.IGNORECASE)


class GuionError(ValueError):
    """Raised when the script cannot be parsed without losing instructions."""


def norm(value: str) -> str:
    value = unicodedata.normalize("NFD", str(value).casefold())
    return "".join(char for char in value if unicodedata.category(char) != "Mn").strip()


def _parse_call(line: str, line_number: int) -> dict[str, Any]:
    match = CALL_RE.fullmatch(line.strip())
    if not match:
        raise GuionError(f"línea {line_number}: llamada LLAMA mal formada")

    tipo = norm(match.group("tipo"))
    resto = match.group("resto").strip()
    attr_match = ATTR_START_RE.search(resto)
    if attr_match:
        nombre_raw = resto[:attr_match.start()].strip()
        attr_text = resto[attr_match.start():].strip()
    else:
        nombre_raw, attr_text = resto, ""

    nombre = nombre_raw.strip()
    if len(nombre) >= 2 and nombre[0] == nombre[-1] and nombre[0] in {"'", '"'}:
        nombre = nombre[1:-1].strip()
    if not nombre or "=" in nombre:
        raise GuionError(f"línea {line_number}: nombre de recurso vacío o ambiguo")

    attrs: dict[str, str] = {}
    if attr_text:
        for token in attr_text.split():
            key, separator, value = token.partition("=")
            key = norm(key)
            if not separator or not value:
                raise GuionError(f"línea {line_number}: atributo inválido '{token}'")
            if key not in {"zona", "entra", "reaccion", "sale"}:
                raise GuionError(f"línea {line_number}: atributo desconocido '{key}'")
            if key in attrs:
                raise GuionError(f"línea {line_number}: atributo duplicado '{key}'")
            attrs[key] = value

    return {
        "tipo": tipo,
        "nombre": nombre,
        "zona": norm(attrs.get("zona", "centro")),
        "entra": norm(attrs.get("entra", "desplaza")),
        "reaccion": norm(attrs["reaccion"]) if attrs.get("reaccion") else None,
        "sale": norm(attrs["sale"]) if attrs.get("sale") else None,
        "linea": line_number,
    }


def parse_bloques(texto: str) -> list[dict[str, Any]]:
    """Parse every non-empty instruction; malformed lines are hard errors."""
    if not isinstance(texto, str) or not texto.strip():
        raise GuionError("guion vacío")

    bloques: list[dict[str, Any]] = []
    actual: dict[str, Any] | None = None

    for line_number, raw_line in enumerate(texto.splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue

        if line.startswith("["):
            if actual is not None:
                bloques.append(actual)
            header = HEADER_RE.fullmatch(line)
            if not header:
                raise GuionError(f"línea {line_number}: encabezado VOZ mal formado")
            voz = header.group("voz").strip()
            if not voz:
                raise GuionError(f"línea {line_number}: VOZ vacía")
            actual = {
                "inicio": float(header.group("inicio")),
                "voz": voz,
                "llamadas": [],
                "linea": line_number,
            }
            continue

        if actual is None:
            raise GuionError(f"línea {line_number}: instrucción fuera de un bloque VOZ")
        if re.match(r"^LLAMA\b", line):
            actual["llamadas"].append(_parse_call(line, line_number))
        else:
            raise GuionError(f"línea {line_number}: instrucción no reconocida '{line[:48]}'")

    if actual is not None:
        bloques.append(actual)
    if not bloques:
        raise GuionError("el guion no contiene bloques VOZ")

    for index, block in enumerate(bloques[:-1]):
        block["fin"] = bloques[index + 1]["inicio"]
    bloques[-1]["fin"] = None
    return bloques


def _aliases(info: dict[str, Any]) -> list[str]:
    values = info.get("alias", [])
    if isinstance(values, str):
        return [values]
    if isinstance(values, (list, tuple)):
        return [str(value) for value in values if str(value).strip()]
    return []


def canon(nombre: str, reg: dict[str, dict[str, Any]]) -> str:
    normalized = norm(nombre)
    if normalized in reg:
        return normalized
    matches = [
        key for key, info in reg.items()
        if normalized in {norm(alias) for alias in _aliases(info)}
    ]
    return matches[0] if len(matches) == 1 else normalized


def _asset_path(asset: str, asset_root: Path | None) -> Path:
    path = Path(asset).expanduser()
    if not path.is_absolute() and asset_root is not None:
        path = asset_root / path
    return path.resolve()


def verificar_asset(info: dict[str, Any], asset_root: Path | None = None) -> tuple[bool, str, dict[str, Any]]:
    """A registry flag never proves readiness; verify the actual local file."""
    asset = info.get("asset")
    if not isinstance(asset, str) or not asset.strip():
        return False, "sin_ruta", {}
    if asset.startswith(("http://", "https://")):
        return False, "remoto_no_descargado", {}
    path = _asset_path(asset, asset_root)
    try:
        stat = path.stat()
    except OSError:
        return False, "archivo_inexistente", {"ruta": str(path)}
    if not path.is_file():
        return False, "no_es_archivo", {"ruta": str(path)}
    if stat.st_size <= 0:
        return False, "archivo_vacio", {"ruta": str(path), "bytes": stat.st_size}
    if info.get("bytes") is not None and int(info["bytes"]) != stat.st_size:
        return False, "bytes_no_coinciden", {"ruta": str(path), "bytes": stat.st_size}
    digest_builder = hashlib.sha256()
    try:
        with path.open("rb") as asset_file:
            for chunk in iter(lambda: asset_file.read(1024 * 1024), b""):
                digest_builder.update(chunk)
    except OSError:
        return False, "error_leyendo_archivo", {"ruta": str(path)}
    digest = digest_builder.hexdigest()
    expected_digest = info.get("sha256")
    if expected_digest and str(expected_digest).lower() != digest:
        return False, "sha256_no_coincide", {
            "ruta": str(path), "bytes": stat.st_size, "sha256": digest,
        }
    return True, "archivo_verificado", {
        "ruta": str(path), "bytes": stat.st_size, "sha256": digest,
    }


def validar(
    bloques: list[dict[str, Any]],
    reg: dict[str, dict[str, Any]],
    asset_root: Path | None = None,
) -> list[str]:
    errores: list[str] = []
    tiempos = [block["inicio"] for block in bloques]

    if any(not math.isfinite(time) or time < 0 for time in tiempos):
        errores.append("los tiempos deben ser finitos y no negativos")
    if tiempos != sorted(tiempos):
        errores.append("bloques desordenados en el tiempo")
    if len(set(tiempos)) != len(tiempos):
        errores.append("marcas de tiempo duplicadas")

    asset_cache: dict[str, tuple[bool, str, dict[str, Any]]] = {}
    alias_owners: dict[str, str] = {}
    for key, info in reg.items():
        for alias in [key, *_aliases(info)]:
            alias_key = norm(alias)
            owner = alias_owners.setdefault(alias_key, key)
            if owner != key:
                errores.append(f"alias ambiguo '{alias}' entre '{owner}' y '{key}'")

    for block in bloques:
        if not block["llamadas"]:
            errores.append(f"línea {block['linea']}: bloque sin llamadas visuales")

        called = {canon(call["nombre"], reg) for call in block["llamadas"]}
        voice_normalized = norm(block["voz"])
        for key, info in reg.items():
            aliases = [key, *_aliases(info)]
            if any(re.search(r"(?<!\w)" + re.escape(norm(alias)) + r"(?!\w)", voice_normalized)
                   for alias in aliases if norm(alias)) and key not in called:
                errores.append(
                    f"nombrado sin llamada visual: {info.get('nombre', key)} "
                    f"en '{block['voz']}'"
                )

        for call in block["llamadas"]:
            tipo, nombre = call["tipo"], call["nombre"]
            key = canon(nombre, reg)
            if norm(nombre) in CANCELADOS:
                errores.append(f"línea {call['linea']}: recurso cancelado '{nombre}'")
            if tipo not in TIPO:
                errores.append(f"línea {call['linea']}: tipo no soportado '{tipo}'")
                continue
            if call["zona"] in {"fondo", "completo"} and tipo != "fondo":
                errores.append(
                    f"línea {call['linea']}: zona {call['zona']} solo para tipo fondo"
                )
            if call["zona"] not in ZONAS_OK:
                errores.append(f"línea {call['linea']}: zona desconocida '{call['zona']}'")
            if call["entra"] not in ENTRA_OK:
                errores.append(f"línea {call['linea']}: entrada no catalogada '{call['entra']}'")
            if call["sale"] not in SALE_OK:
                errores.append(f"línea {call['linea']}: salida no catalogada '{call['sale']}'")

            if tipo in ASSET_TYPES:
                info = reg.get(key)
                if info is None:
                    errores.append(
                        f"línea {call['linea']}: recurso '{nombre}' ausente del inventario; "
                        "requiere búsqueda y preparación"
                    )
                    continue
                if key not in asset_cache:
                    asset_cache[key] = verificar_asset(info, asset_root)
                verified, status, details = asset_cache[key]
                if not verified:
                    errores.append(
                        f"línea {call['linea']}: asset '{nombre}' no está listo "
                        f"({status}: {details.get('ruta', info.get('asset', 'sin ruta'))})"
                    )
                for dimension in ("alto", "ancho"):
                    value = info.get(dimension)
                    if value is not None and (not isinstance(value, (int, float)) or value <= 0):
                        errores.append(
                            f"línea {call['linea']}: dimensión '{dimension}' inválida para '{nombre}'"
                        )

    return errores


def caja(
    tipo: str,
    nombre: str,
    zona: str,
    reg: dict[str, dict[str, Any]],
    canonical_key: str | None = None,
) -> dict[str, Any]:
    if tipo not in TIPO:
        raise ValueError(f"tipo no soportado para composición: {tipo}")
    if tipo == "lugar":
        zona = ZONA_LUGAR.get(zona, zona)
    profundidad, alto_objetivo, ancho_maximo = TIPO[tipo]
    info = reg.get(canonical_key or norm(nombre), {})
    alto_fuente = int(info.get("alto", alto_objetivo))
    ancho_fuente = int(info.get("ancho", 500))
    if alto_fuente <= 0 or ancho_fuente <= 0:
        raise ValueError(f"dimensiones inválidas para '{nombre}'")

    escala = alto_objetivo / alto_fuente
    ancho = int(round(ancho_fuente * escala))
    if ancho > ancho_maximo:
        escala *= ancho_maximo / ancho
        ancho = ancho_maximo
    alto = int(round(alto_fuente * escala))
    x = ZONA_X.get(zona, 280)

    if tipo == "lugar":
        # Keep the two visible side windows disjoint; the rest of each wide
        # matte-painting may safely extend beyond the frame.
        x = -ancho + 500 if zona == "fondo-izquierda" else 580
    if tipo == "titulo":
        x, y = (CANVAS_WIDTH - min(ancho, 980)) // 2, 70
    elif zona == "arriba":
        y = 150
    elif tipo == "fondo":
        x, y, ancho, alto, escala = 0, 0, CANVAS_WIDTH, CANVAS_HEIGHT, 1.0
    else:
        y = CANVAS_HEIGHT - 140 - alto

    return {
        "x": int(x), "y": int(y), "ancho": int(ancho), "alto": int(alto),
        "escala": round(float(escala), 4), "z": profundidad, "zona": zona,
    }


def encime(a: dict[str, Any], b: dict[str, Any]) -> bool:
    if a["z"] != b["z"]:
        return False
    overlap_x = max(0, min(a["x"] + a["ancho"], b["x"] + b["ancho"]) - max(a["x"], b["x"]))
    overlap_y = max(0, min(a["y"] + a["alto"], b["y"] + b["alto"]) - max(a["y"], b["y"]))
    return overlap_x > 0 and overlap_y > 0


def _kf(
    time: float,
    position: dict[str, Any],
    opacity: float = 1.0,
    dx: int = 0,
    dy: int = 0,
    scale_mult: float = 1.0,
    easing: str = "ease-out",
) -> dict[str, Any]:
    return {
        "t": round(time, 3), "x": position["x"] + dx, "y": position["y"] + dy,
        "escala": round(position["escala"] * scale_mult, 4),
        "opacidad": opacity, "easing": easing,
    }


def _keyframes(
    block: dict[str, Any], call: dict[str, Any] | None,
    position: dict[str, Any], previous: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    start = block["inicio"]
    end = block["fin"] if block["fin"] is not None else start
    duration = min(0.6, max(0.2, end - start))
    entrance = call["entra"] if call else "desplaza"

    if previous and (previous["x"] != position["x"] or previous["y"] != position["y"]
                    or previous["escala"] != position["escala"]):
        frames = [
            _kf(start, previous),
            _kf(start + duration, position, easing="ease-in-out"),
        ]
    elif entrance == "crece":
        frames = [_kf(start, position, 0, dy=40, scale_mult=0.82), _kf(start + duration, position)]
    elif entrance == "avanza":
        offset = 220 if position["zona"] == "derecha" else -220
        frames = [_kf(start, position, 0, dx=offset), _kf(start + duration, position)]
    elif entrance == "castillo-gloria":
        frames = [_kf(start, position, 0, dy=90, scale_mult=0.9),
                  _kf(start + duration, position, easing="ease-out")]
    elif entrance in {"cae", "bajan-brillo"}:
        frames = [_kf(start, position, 0, dy=-160), _kf(start + duration, position, easing="ease-in")]
    elif entrance == "estampa":
        frames = [_kf(start, position, 0, scale_mult=1.35), _kf(start + 0.25, position, easing="ease-in")]
    else:
        frames = [_kf(start, position, 0), _kf(start + duration, position)]

    reaction = call.get("reaccion") if call else None
    if reaction:
        dx = 30 if reaction.startswith("mira") else -70 if reaction == "retrocede" else 0
        scale = 1.05 if reaction in {"bloquea", "crece"} else 1.0
        frames.append(_kf(min(end, start + duration + 0.4), position,
                          dx=dx, scale_mult=scale, easing="ease-in-out"))
    if call and call.get("sale") == "desvanece":
        frames.extend([
            _kf(max(start, end - 0.4), position),
            _kf(end, position, opacity=0.0, easing="ease-in"),
        ])
    return frames


def _layout_characters(
    state: dict[tuple[str, str], dict[str, Any]],
) -> None:
    """Coreografia de teatro base Urraca v03.

    Protagonista (primero en entrar) centro 70% solo; al entrar rival se
    desplaza a izquierda 65% y rival derecha 60% grande. Secundarios se
    apartan al centro-fondo 45% con opacidad menor. Nada acumulado chico,
    cajas sin encime y dentro del lienzo. Cada bloque el motor marca
    movimiento en keyframes de quien entra, se desplaza o escala.
    """
    characters = [actor for actor in state.values() if actor["tipo"] == "personaje"]
    if not characters:
        return
    roles = ["protagonista", "rival"] + ["secundario"] * max(0, len(characters) - 2)
    for actor, rol in zip(characters, roles):
        actor["rol"] = rol
    if len(characters) == 1:
        plan = [(1344, 540, 620, 1.0, "centro")]
    elif len(characters) == 2:
        # dos personajes 55-60% alto cada uno (v03): cap ancho no
        # debe achicar protagonista ancha a 49% (defecto Urraca M1M12)
        plan = [(1248, 300, 600, 1.0, "izquierda"),
                (1040, 855, 470, 1.0, "derecha")]
    else:
        hay_busto = any(a["pos"]["ancho"] / max(1, a["pos"]["alto"]) > 0.75
                        for a in characters)
        if hay_busto:  # teatro busto: prota/rival grandes, secundario fondo
            plan = [(1248, 340, 520, 1.0, "izquierda"),
                    (1152, 820, 460, 1.0, "derecha")] + \
                   [(864, 560, 260, 0.82, "centro")] * (len(characters) - 2)
        else:
            plan = [(1248, 225, 380, 1.0, "izquierda"),
                    (1152, 855, 380, 1.0, "derecha")] + \
                   [(864, 540, 240, 0.82, "centro")] * (len(characters) - 2)
    for actor, (alto_obj, cx, ancho_max, opacidad, zona) in zip(characters, plan):
        pos = actor["pos"]
        ratio = pos["ancho"] / max(1, pos["alto"])
        if ratio > 0.75:  # busto: recorte central 70%, hombros pueden solapar, caras no
            ratio *= 0.7
            ancho_max = int(ancho_max * 1.35)
            cx = 360 if actor.get("rol") == "protagonista" and len(characters) > 1 else cx
        alto = alto_obj
        ancho = int(round(alto * ratio))
        if ancho > ancho_max:
            ancho = ancho_max
            alto = int(round(ancho / max(0.01, ratio)))
        pos["ancho"], pos["alto"] = ancho, alto
        pos["x"] = max(0, min(CANVAS_WIDTH - ancho, cx - ancho // 2))
        pos["y"] = CANVAS_HEIGHT - 140 - alto
        pos["zona"] = zona
        actor["opacidad"] = opacidad

def coreografiar(
    bloques: list[dict[str, Any]],
    reg: dict[str, dict[str, Any]],
    asset_root: Path | None = None,
) -> list[dict[str, Any]]:
    state: dict[tuple[str, str], dict[str, Any]] = {}
    escenas: list[dict[str, Any]] = []

    for block in bloques:
        previous_positions = {key: dict(actor["pos"]) for key, actor in state.items()}
        calls_by_key: dict[tuple[str, str], dict[str, Any]] = {}

        for call in block["llamadas"]:
            key = (call["tipo"], canon(call["nombre"], reg))
            if call["sale"] == "sale":
                state.pop(key, None)
                continue
            if call["tipo"] == "titulo":
                for existing in [item for item in state if item[0] == "titulo"]:
                    state.pop(existing, None)
            info = reg.get(key[1], {})
            display_name = info.get("nombre", call["nombre"])
            position = caja(call["tipo"], display_name, call["zona"], reg, key[1])
            verified, asset_status, asset_details = (True, "no_requerido", {})
            if call["tipo"] in ASSET_TYPES:
                verified, asset_status, asset_details = verificar_asset(info, asset_root)
            state[key] = {
                "nombre": display_name,
                "tipo": call["tipo"],
                "asset": info.get("asset"),
                "origen": info.get("fuente", info.get("origen")),
                "estado_asset": asset_status if verified else "bloqueado",
                "asset_verificado": verified,
                "asset_bytes": asset_details.get("bytes"),
                "asset_sha256": asset_details.get("sha256"),
                "pos": position,
                "animacion": call["entra"],
                "reaccion": call["reaccion"],
                "sale": call["sale"],
                "titulo": call["nombre"] if call["tipo"] == "titulo" else None,
            }
            calls_by_key[key] = call

        # Teatro Urraca: personaje no llamado en el bloque sale de escena
        # (protagonista, primero en entrar, queda siempre).
        llamados = {k for k in calls_by_key if k[0] == "personaje"}
        personajes_estado = [k for k in state if k[0] == "personaje"]
        if llamados and personajes_estado:
            protagonista = personajes_estado[0]
            for key in personajes_estado:
                if key != protagonista and key not in llamados:
                    state.pop(key, None)
        _layout_characters(state)

        for key, actor in state.items():
            current_call = calls_by_key.get(key)
            previous = previous_positions.get(key)
            moved = previous is not None and (
                previous["x"] != actor["pos"]["x"]
                or previous["y"] != actor["pos"]["y"]
                or previous["escala"] != actor["pos"]["escala"]
            )
            if current_call is not None or moved:
                actor["keyframes"] = _keyframes(
                    block, current_call, actor["pos"], previous if moved else None
                )

        for key, actor in state.items():
            actor["llamado_en_escena"] = key in calls_by_key
        actors_snapshot = json.loads(json.dumps(list(state.values()), ensure_ascii=False))
        def _cara(pos):
            return {"x": pos["x"] + pos["ancho"] * 0.3, "y": pos["y"],
                    "ancho": pos["ancho"] * 0.4, "alto": pos["alto"] / 3, "z": pos["z"]}
        collisions = [
            [a["nombre"], b["nombre"]]
            for index, a in enumerate(actors_snapshot)
            for b in actors_snapshot[index + 1:]
            if (encime(_cara(a["pos"]), _cara(b["pos"]))
                if a["tipo"] == b["tipo"] == "personaje"
                else encime(a["pos"], b["pos"]))
        ]
        escenas.append({
            "inicio": block["inicio"],
            "fin": block["fin"],
            "voz": block["voz"],
            "actores": actors_snapshot,
            "encimes": collisions,
        })
        for key, call in calls_by_key.items():
            if call["sale"] == "desvanece":
                state.pop(key, None)

    return escenas


def motor(
    texto: str,
    reg: dict[str, dict[str, Any]],
    duracion_total: float | None = None,
    asset_root: str | Path | None = None,
) -> dict[str, Any]:
    root = Path(asset_root).expanduser().resolve() if asset_root is not None else None
    try:
        bloques = parse_bloques(texto)
    except GuionError as error:
        return {"version": VERSION, "ok": False, "errores": [str(error)], "escenas": []}

    errores = validar(bloques, reg, root)
    if duracion_total is None:
        errores.append("falta duración total verificada del audio (--duracion-total)")
    elif not isinstance(duracion_total, (int, float)) or not math.isfinite(duracion_total):
        errores.append("duración total inválida: debe ser un número finito")
    elif duracion_total <= bloques[-1]["inicio"]:
        errores.append("la duración total debe ser mayor que el inicio del último bloque")
    else:
        bloques[-1]["fin"] = float(duracion_total)

    for block in bloques[:-1]:
        if block["fin"] <= block["inicio"]:
            errores.append(f"bloque en línea {block['linea']} sin duración positiva")

    if errores:
        return {"version": VERSION, "ok": False, "errores": errores, "escenas": []}

    scenes = coreografiar(bloques, reg, root)
    return {"version": VERSION, "ok": True, "errores": [], "escenas": scenes}


def cargar_registro(path: str | Path) -> dict[str, dict[str, Any]]:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("el inventario JSON debe ser un objeto")
    registry: dict[str, dict[str, Any]] = {}

    def visit(mapping: dict[str, Any]) -> None:
        for name, value in mapping.items():
            if not isinstance(value, dict):
                continue
            if REGISTRY_FIELDS.intersection(value):
                key = norm(name)
                if key in registry:
                    raise ValueError(f"recurso duplicado en inventario: {name}")
                registry[key] = {**value, "nombre": value.get("nombre", name)}
            else:
                visit(value)

    visit(raw)
    return registry


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Kingdoms VOZ/LLAMA scene motor")
    parser.add_argument("guion", help="archivo de guion VOZ/LLAMA")
    parser.add_argument("registro", help="inventario JSON de recursos")
    parser.add_argument("--duracion-total", type=float, required=True,
                        help="duración real del audio en segundos")
    parser.add_argument("--asset-root", default=".",
                        help="directorio base de rutas relativas del inventario")
    args = parser.parse_args(argv)

    try:
        script = Path(args.guion).read_text(encoding="utf-8")
        registry = cargar_registro(args.registro)
        result = motor(script, registry, args.duracion_total, args.asset_root)
    except (OSError, json.JSONDecodeError, ValueError) as error:
        print(json.dumps({"version": VERSION, "ok": False, "errores": [str(error)], "escenas": []},
                         ensure_ascii=False, indent=2))
        return 2

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
