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
                   "flow_declarado", "hf_declarado"}
ESTILOS_PROHIBIDOS = {"vector", "vector_moderno", "foto_moderna",
                      "foto", "digital_moderno", "fondo_azul_digital",
                      "ilustracion_moderna", "render_3d", "stock"}
GENERADOS = {"flow_declarado", "hf_declarado"}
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


def validar_inventario(inventory: dict) -> list[str]:
    """Errores oleo estricto de recursos, variantes y fondos por escena."""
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
                 "asset": fondo.get("path", "")})
    return errores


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
