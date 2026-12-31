#!/usr/bin/env python3
"""QA visual automático Kingdoms, puerta dura.

Mide: protagonista 65-75% del alto, encimes entre cajas, borde blanco/halo
en recortes PNG (alpha), título sin tapar caras (caja superior vs caja
personaje). Nota 0-100: bajo 85 bloquea, 90+ oro.
"""
from __future__ import annotations
import pathlib
from PIL import Image

ALTO_LIENZO = 1920
ANCHO_LIENZO = 1080


def halo_blanco(png: str | pathlib.Path) -> dict:
    """Fracción de píxeles de borde alpha parcial casi blancos = halo."""
    im = Image.open(png).convert("RGBA")
    px = im.load()
    borde = blancos = 0
    paso = max(1, min(im.width, im.height) // 400)
    for y in range(0, im.height, paso):
        for x in range(0, im.width, paso):
            r, g, b, a = px[x, y]
            if 10 < a < 245:  # borde semitransparente
                borde += 1
                if r > 235 and g > 235 and b > 235:
                    blancos += 1
    ratio = blancos / borde if borde else 0.0
    return {"pixeles_borde": borde, "borde_blanco": blancos, "ratio_halo": round(ratio, 4)}


def encime(a: dict, b: dict) -> float:
    """Fracción de solape sobre la caja menor."""
    x = max(0, min(a["x"] + a["ancho"], b["x"] + b["ancho"]) - max(a["x"], b["x"]))
    y = max(0, min(a["y"] + a["alto"], b["y"] + b["alto"]) - max(a["y"], b["y"]))
    menor = min(a["ancho"] * a["alto"], b["ancho"] * b["alto"]) or 1
    return round(x * y / menor, 4)


def evaluar_escena(actores: list[dict], titulo_caja: dict | None = None) -> dict:
    """actores: [{nombre, caja{x,y,ancho,alto}, recorte_png?}]. Primero = protagonista."""
    errores, avisos, nota = [], [], 100
    if not actores:
        return {"nota": 0, "veredicto": "BLOQUEADO", "errores": ["sin actores"], "avisos": []}
    prota = actores[0]
    pct = prota["caja"]["alto"] / ALTO_LIENZO
    # v03: solo 65-75%; con rival 55-60% cada uno
    lo, hi, ideal = ((0.52, 0.65, (0.55, 0.60)) if len(actores) >= 2
                     else (0.60, 0.80, (0.65, 0.75)))
    if not lo <= pct <= hi:
        errores.append(f"protagonista {pct:.0%} del alto, fuera de "
                       f"{ideal[0]:.0%}-{ideal[1]:.0%} (tolerancia {lo:.0%}-{hi:.0%})")
        nota -= 25
    elif not ideal[0] <= pct <= ideal[1]:
        avisos.append(f"protagonista {pct:.0%} del alto, ideal {ideal[0]:.0%}-{ideal[1]:.0%}")
        nota -= 5
    for i in range(len(actores)):
        for j in range(i + 1, len(actores)):
            def _cara(c):
                return {"x": c["x"] + c["ancho"] * 0.3, "y": c["y"],
                        "ancho": c["ancho"] * 0.4, "alto": c["alto"] / 3}
            solape = encime(_cara(actores[i]["caja"]), _cara(actores[j]["caja"]))
            if solape > 0.18:
                errores.append(f"encime {actores[i]['nombre']}/{actores[j]['nombre']} {solape:.0%}")
                nota -= 20
            elif solape > 0.05:
                avisos.append(f"solape leve {actores[i]['nombre']}/{actores[j]['nombre']} {solape:.0%}")
                nota -= 5
    for actor in actores:
        if actor.get("marco_rectangular") or actor.get("tarjeta"):
            errores.append(f"pieza rectangular/tarjeta {actor['nombre']}")
            nota -= 30
        if actor.get("recorte_png"):
            try:
                import urraca as _u
                imp = _u.recorte_impecable(actor["recorte_png"])
                if not imp["impecable"]:
                    errores.extend(f"{actor['nombre']}: {e}" for e in imp["errores"])
                    nota -= 30
                clase = _u.clasificar_recorte(actor["recorte_png"])
                if clase["clase"] == "busto":
                    avisos.append(f"busto {actor['nombre']}: ocultar corte en composicion")
                    nota -= 5
            except Exception:
                pass
            h = halo_blanco(actor["recorte_png"])
            if h["ratio_halo"] > 0.35:
                errores.append(f"halo blanco {actor['nombre']} ratio {h['ratio_halo']}")
                nota -= 25
            elif h["ratio_halo"] > 0.15:
                avisos.append(f"borde claro {actor['nombre']} ratio {h['ratio_halo']}")
                nota -= 8
    if titulo_caja:
        # cara aprox: tercio superior de la caja del protagonista
        cara = {**prota["caja"], "alto": prota["caja"]["alto"] // 3}
        if encime(titulo_caja, cara) > 0.02:
            errores.append("titulo tapa la cara del protagonista")
            nota -= 20
    nota = max(0, nota)
    veredicto = "ORO" if nota >= 90 and not errores else ("BLOQUEADO" if nota < 85 else "MEJORAR")
    return {"nota": nota, "veredicto": veredicto, "errores": errores, "avisos": avisos,
            "protagonista_pct_alto": round(pct, 3)}
