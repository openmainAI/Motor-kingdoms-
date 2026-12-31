#!/usr/bin/env python3
"""Puerta OLEO ESTRICTO Kingdoms (orden Alejandro 30 dic 2026).

Todo elemento en pantalla: personaje, herramienta, espada, escudo,
guerra, representacion o fondo debe ser oleo real / pintura historica /
representacion de epoca, o Flow/HF en estilo oleo DECLARADO. Nada vector
moderno, foto moderna ni fondo azul digital. Si no hay exacto en oleo,
se pide a Google Flow en estilo oleo declarado, nunca se disfraza.

La puerta principal es el metadato de origen verificado en inventario
(campo `estilo` u `origen`), no adivinanza visual. Las senales visuales
(azul digital extremo, colores planos de vector) son apoyo y se reportan.
"""
from __future__ import annotations
import unicodedata

ESTILOS_VALIDOS = {"oleo_museo", "pintura_historica", "representacion_epoca",
                   "flow_declarado", "hf_declarado", "generado_declarado"}
ESTILOS_PROHIBIDOS = {"vector", "vector_moderno", "foto_moderna",
                      "foto", "digital_moderno", "fondo_azul_digital",
                      "ilustracion_moderna", "render_3d", "stock"}
GENERADOS = {"flow_declarado", "hf_declarado", "generado_declarado"}
# alias historicos aceptados solo si declaran oleo/epoca sin ambiguedad
ALIAS = {"oleo": "oleo_museo", "oil": "oleo_museo",
         "oil_on_canvas": "oleo_museo", "pintura": "pintura_historica",
         "epoca": "representacion_epoca",
         "grabado_epoca": "representacion_epoca",
         "miniatura_epoca": "representacion_epoca"}


def _norm(v) -> str:
    s = unicodedata.normalize("NFKD", str(v or ""))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return s.strip().lower().replace(" ", "_").replace("-", "_")


def estilo_de(recurso: dict) -> str:
    """Estilo declarado normalizado; '' si no declara ninguno valido."""
    for campo in ("estilo", "origen", "estilo_origen", "tipo_estilo"):
        v = _norm(recurso.get(campo))
        if v:
            return ALIAS.get(v, v)
    return ""


def validar_recurso(nombre: str, recurso: dict) -> list[str]:
    errores = []
    estilo = estilo_de(recurso)
    if not estilo:
        errores.append(
            f"{nombre}: sin estilo declarado, oleo estricto exige campo "
            f"estilo/origen en {sorted(ESTILOS_VALIDOS)}; si no hay oleo "
            "exacto, pedir a Google Flow en estilo oleo declarado")
        return errores
    if estilo in ESTILOS_PROHIBIDOS or estilo not in ESTILOS_VALIDOS:
        errores.append(
            f"{nombre}: estilo '{estilo}' rechazado por oleo estricto; "
            "nada vector moderno, foto moderna ni fondo azul digital; "
            "usar oleo museo exacto o flow_declarado/hf_declarado")
        return errores
    # senales duras en metadatos: archivo/fuente vectorial aunque diga oleo
    for campo in ("asset", "original", "source_url", "image_url", "fuente"):
        v = str(recurso.get(campo, "")).lower()
        if v.endswith(".svg") or ".svg" in v or "vector" in v:
            errores.append(
                f"{nombre}: {campo} vectorial ({recurso.get(campo)}) "
                "rechazado por oleo estricto aunque declare oleo")
            break
    if estilo in GENERADOS:
        qa = recurso.get("qa_visual", recurso.get("qa", {}).get("final_score", 0)
                         if isinstance(recurso.get("qa"), dict) else 0)
        if not isinstance(qa, (int, float)) or qa < 8:
            errores.append(
                f"{nombre}: {estilo} sin QA visual 8+ declarado "
                "(generado nunca disfrazado de museo)")
    return errores


def validar_inventario(inventory: dict, base=None,
                       exigir_contrato: bool = False) -> list[str]:
    """Errores oleo estricto de recursos, variantes y fondos por escena.

    Con exigir_contrato=True aplica gate_oleo_estricto completo
    (visual_contract + SHA + fondo HD que bloquea)."""
    if exigir_contrato:
        return gate_oleo_estricto(inventory, base)
    errores = []
    for clave, res in inventory.get("resources", {}).items():
        nombre = res.get("nombre", clave)
        errores += validar_recurso(nombre, res)
        for esc, estilo_var in (res.get("variantes_estilo") or {}).items():
            errores += validar_recurso(
                f"{nombre} variante escena {esc}",
                {**res, "estilo": estilo_var, "asset": (res.get(
                    "variantes_por_escena") or {}).get(str(esc), "")})
    for esc, fondo in (inventory.get("fondos_por_escena") or {}).items():
        if isinstance(fondo, dict):
            errores += validar_recurso(
                f"fondo escena {esc}",
                {"estilo": fondo.get("estilo") or fondo.get("origen"),
                 "asset": fondo.get("path", ""), "qa_visual": fondo.get("qa_visual", 9)})
            errores += validar_fondo(f"fondo escena {esc}", fondo)
    return errores


def validar_fondo(nombre: str, fondo: dict) -> list[str]:
    """Fondo Kingdoms a fuerzas Google Flow escenario vacio oleo.

    Orden Alejandro 30 dic 2026: exclusivamente escenario vacio estilo
    oleo, sin personajes ni nada; nunca retrato protagonista como fondo.
    """
    errores=[]
    estilo=estilo_de(fondo)
    if estilo!="flow_declarado":
        errores.append(f"{nombre}: fondo debe ser flow_declarado Google Flow escenario vacio oleo, no '{estilo or 'sin estilo'}'")
    if fondo.get("escenario_vacio") is not True:
        errores.append(f"{nombre}: falta escenario_vacio=true (sin personajes ni nada)")
    if fondo.get("sin_personajes") is not True:
        errores.append(f"{nombre}: falta sin_personajes=true")
    for campo in ("personaje","protagonista","retrato","personajes"):
        if fondo.get(campo):
            errores.append(f"{nombre}: {campo} en fondo rechazado, escenario vacio")
    contrato=fondo.get("visual_contract") or {}
    if isinstance(contrato,dict) and contrato:
        if contrato.get("source_kind")!="google_flow_oil":
            errores.append(f"{nombre}: visual_contract source_kind debe ser google_flow_oil")
        if contrato.get("escenario_vacio") is not True or contrato.get("sin_personajes") is not True:
            errores.append(f"{nombre}: contrato sin escenario_vacio/sin_personajes true")
    return errores


def prompt_flow_fondo(escenario: str) -> str:
    return (f"Oil painting on canvas, empty historical interior/exterior, {escenario}, "
            "no people, no characters, no portraits, no figures, no animals, "
            "visible brushstrokes, warm golden light, stone architecture, "
            "vertical 9:16, no text, no watermark, no modern objects")


def prompt_flow_oleo(elemento: str, contexto: str = "") -> str:
    """Prompt listo para Google Flow: oleo exacto, vivo, sin moderno."""
    return (
        f"Oil painting on canvas, historical museum style, {elemento}"
        f"{', ' + contexto if contexto else ''}, 15th century Spain, "
        "visible brushstrokes, warm golden light, saturated vivid color, "
        "high contrast, chiaroscuro, period-accurate costume and heraldry, "
        "full scene depth, alive and premium, vertical 9:16 composition, "
        "no modern vector, no flat digital illustration, no photograph, "
        "no blue digital background, no text, no watermark")


def senales_visuales(im) -> dict:
    """Apoyo visual: azul digital extremo y colores planos tipo vector.

    No sustituye el metadato; se reporta y solo bloquea en extremo.
    """
    small = im.convert("RGB").resize((108, 192))
    px = list(small.getdata())
    azul = sum(1 for r, g, b in px
               if b > 170 and b > r + 70 and b > g + 40) / len(px)
    colores = len(set(px))
    return {"azul_digital_ratio": round(azul, 3),
            "colores_unicos_muestra": colores,
            "azul_digital_extremo": azul > 0.35,
            "planos_vector_sospecha": colores < 900}


# --- Contrato visual por recurso (auditoria GPT 30 dic 2026) ---
# Procedencia verificable + revision visual Muse vinculada al SHA exacto.
# Un qa_visual alto no demuestra oleo; el contrato si exige tecnica,
# derechos, flags en False explicito, nota de estilo >=9 y hash aprobado.
import hashlib
import pathlib

SOURCE_KINDS = {"museum_oil", "google_flow_oil", "hf_oil",
                "historical_painting", "period_representation",
                "generated_oil_declared"}
GENERATED_KINDS = {"google_flow_oil", "hf_oil", "generated_oil_declared"}
FONDO_LADO_MIN = 1920


def sha256_file(path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _contrato_errores(nombre, contrato, asset, base):
    errores = []
    if not isinstance(contrato, dict):
        return [f"{nombre}: falta visual_contract (oleo estricto exige "
                "procedencia verificable y revision Muse por SHA)"]
    if contrato.get("render_style") != "historical_oil":
        errores.append(f"{nombre}: render_style no es historical_oil")
    for flag in ("vector_art", "modern_photo", "digital_flat", "cgi_3d"):
        if contrato.get(flag) is not False:
            errores.append(f"{nombre}: {flag} no esta explicitamente en False")
    kind = contrato.get("source_kind")
    if kind not in SOURCE_KINDS:
        errores.append(f"{nombre}: source_kind '{kind}' no autorizado "
                       f"para oleo {sorted(SOURCE_KINDS)}")
    elif kind in GENERATED_KINDS:
        # generated_oil_declared: aportado por Alejandro, herramienta no
        # confirmada; se declara generado sin inventar Flow/HF y se
        # vincula a la referencia de epoca por SHA.
        campos = (("provider", "generation_declared", "reference_sha256")
                  if kind == "generated_oil_declared" else
                  ("provider", "prompt_sha256", "generation_declared"))
        for campo in campos:
            if not contrato.get(campo):
                errores.append(f"{nombre}: generado sin {campo} declarado")
        esperado = {"google_flow_oil": "Google Flow",
                    "hf_oil": "Hugging Face"}.get(kind)
        if esperado and contrato.get("provider") != esperado:
            errores.append(f"{nombre}: provider debe ser {esperado} para {kind}")
    else:
        for campo in ("medium", "source_url", "rights_status"):
            if not contrato.get(campo):
                errores.append(f"{nombre}: falta procedencia {campo}")
        if contrato.get("rights_status") != "verified":
            errores.append(f"{nombre}: derechos/licencia sin verificar")
        medium = _norm(contrato.get("medium"))
        if not any(k in medium for k in ("oleo", "oil", "temple", "tempera",
                                          "fresco", "tabla", "panel", "miniatura",
                                          "manuscrito", "mural", "temple")):
            errores.append(f"{nombre}: tecnica '{contrato.get('medium')}' "
                           "no acreditada como oleo/pintura historica")
    score = contrato.get("style_score")
    if not isinstance(score, (int, float)) or not 9.0 <= score <= 10:
        errores.append(f"{nombre}: style_score {score} inferior a 9/10 "
                       "(revision de tecnica oleo, no nota tecnica)")
    if contrato.get("reviewer") != "Muse":
        errores.append(f"{nombre}: falta aprobacion visual de Muse")
    if not asset:
        errores.append(f"{nombre}: falta archivo asset")
        return errores
    if base is not None:
        root = pathlib.Path(base).resolve()
        path = (root / asset).resolve()
        if not path.is_relative_to(root):
            errores.append(f"{nombre}: ruta fuera de la produccion")
        elif not path.is_file():
            errores.append(f"{nombre}: asset no existe {asset}")
        elif contrato.get("reviewed_asset_sha256") != sha256_file(path):
            errores.append(f"{nombre}: SHA distinto del archivo aprobado "
                           "por Muse (cambio un byte, se re-revisa)")
    elif not contrato.get("reviewed_asset_sha256"):
        errores.append(f"{nombre}: falta reviewed_asset_sha256")
    return errores


def gate_oleo_estricto(inventory: dict, base=None) -> list[str]:
    """Puerta dura con contrato: recursos, variantes y fondos.

    Fondos: contrato oleo + resolucion lado mayor >=1920 que BLOQUEA
    si baja (antes fondo_ok solo avisaba suave)."""
    errores = []
    resources = inventory.get("resources")
    if not isinstance(resources, dict) or not resources:
        return ["inventario vacio o invalido para puerta oleo"]
    for clave, res in resources.items():
        nombre = res.get("nombre", clave)
        errores += validar_recurso(nombre, res)
        errores += _contrato_errores(nombre, res.get("visual_contract"),
                                      res.get("asset"), base)
        contratos_var = res.get("variantes_visual_contract") or {}
        for esc, ruta_var in (res.get("variantes_por_escena") or {}).items():
            if ruta_var == res.get("asset"):
                continue  # mismo archivo, mismo contrato aprobado
            contrato = contratos_var.get(ruta_var) or contratos_var.get(str(esc))
            errores += _contrato_errores(
                f"{nombre} variante escena {esc}", contrato, ruta_var, base)
    for esc, fondo in (inventory.get("fondos_por_escena") or {}).items():
        if not isinstance(fondo, dict):
            errores.append(f"fondo escena {esc}: sin contrato oleo")
            continue
        errores += validar_recurso(
            f"fondo escena {esc}",
            {"estilo": fondo.get("estilo") or fondo.get("origen"),
             "asset": fondo.get("path", ""), "qa_visual": fondo.get("qa_visual", 9)})
        errores += validar_fondo(f"fondo escena {esc}", fondo)
        errores += _contrato_errores(f"fondo escena {esc}",
                                      fondo.get("visual_contract"),
                                      fondo.get("path"), base)
        if base is not None and fondo.get("path"):
            path = pathlib.Path(base) / fondo["path"]
            if path.is_file():
                try:
                    from PIL import Image
                    with Image.open(path) as im:
                        lado = max(im.size)
                    if lado < FONDO_LADO_MIN:
                        errores.append(
                            f"fondo escena {esc}: resolucion lado mayor "
                            f"{lado}px < {FONDO_LADO_MIN}px, BLOQUEA "
                            "(fondo placa HD vivido, no suave)")
                except Exception as error:
                    errores.append(f"fondo escena {esc}: no se pudo medir "
                                   f"resolucion: {error}")
    return errores
