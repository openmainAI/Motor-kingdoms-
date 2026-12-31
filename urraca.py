#!/usr/bin/env python3
"""Reglas ejecutables base Urraca v03 dorado para el motor Kingdoms.

1 Cuerpo completo primero. 2 Gloria sin marco. 5 Fondo placa nitido.
6 Hook frame 0. 7 Puerta QA 90. (3 coreografia en motor, 4 en timestamps)
"""
from __future__ import annotations
import pathlib
from PIL import Image

ALTO = 1920
FONDO_LADO_MIN = 1920


def clasificar_recorte(png: str | pathlib.Path) -> dict:
    """Figura completa vs busto por alpha: proporcion, pies, borde inferior."""
    im = Image.open(png).convert("RGBA")
    alpha = im.getchannel("A")
    bbox = alpha.getbbox()
    if not bbox:
        return {"clase": "vacio", "score": 0, "error": "recorte sin sujeto"}
    x0, y0, x1, y1 = bbox
    ancho, alto = x1 - x0, y1 - y0
    proporcion = alto / max(1, ancho)
    # pies: masa alpha en el 4% inferior del bbox, repartida en dos mitades
    franja = alpha.crop((x0, max(y0, y1 - max(2, alto // 25)), x1, y1))
    pix = list(franja.getdata())
    masa_inferior = sum(1 for v in pix if v > 128) / max(1, len(pix))
    llega_borde = y1 >= im.height - 2
    # cuerpo completo: alto y esbelto, con pies (masa inferior baja-media)
    if proporcion >= 1.9:
        clase, score = "cuerpo_completo", 100
    elif proporcion >= 1.55:
        clase, score = "medio_cuerpo", 70
    else:
        clase, score = "busto", 40
    return {
        "clase": clase, "score": score, "ancho": ancho, "alto": alto,
        "proporcion": round(proporcion, 3),
        "masa_inferior": round(masa_inferior, 3),
        "llega_borde_inferior": llega_borde,
        "exige_ocultar_corte": clase == "busto",
        "rank": score + min(20, alto // 100),
    }


def rankear_candidatos(candidatos: list[dict]) -> list[dict]:
    """Cuerpo completo primero: titulo figura completa + resolucion."""
    claves = ("full length", "full-length", "cuerpo completo", "standing", "de pie")
    def puntos(c):
        titulo = str(c.get("title", "")).casefold()
        return (100 if any(k in titulo for k in claves) else 0) \
            + min(40, int(c.get("height_real") or c.get("height") or 0) // 100) \
            + (20 if int(c.get("height_real") or 1) > int(c.get("width_real") or 0) else 0)
    return sorted(candidatos, key=puntos, reverse=True)


def fondo_ok(ancho: int, alto: int, sha256: str = "", quemados: list[str] | None = None) -> dict:
    lado = max(ancho, alto)
    errores, avisos = [], []
    if lado < FONDO_LADO_MIN:
        avisos.append(f"fondo suave: lado mayor {lado}px < {FONDO_LADO_MIN}px")
    if sha256 and quemados and sha256 in quemados:
        errores.append("fondo placa reciclado de otro tema (quemado en banco)")
    return {"ok": not errores, "nitido": lado >= FONDO_LADO_MIN,
            "lado_mayor": lado, "errores": errores, "avisos": avisos}


def hook_frame0(titulo: str | None, protagonista_pct: float,
                protagonista_visible: bool = True) -> dict:
    errores = []
    if not titulo or len(titulo.strip()) < 3:
        errores.append("frame0 sin titulo serif marfil arriba")
    if not protagonista_visible:
        errores.append("frame0 sin protagonista visible")
    if protagonista_pct < 0.60:
        errores.append(f"frame0 protagonista {protagonista_pct:.0%} < 60% del alto")
    return {"ok": not errores, "errores": errores,
            "titulo": titulo, "protagonista_pct": round(protagonista_pct, 3)}


def gloria_ok(actor: dict) -> dict:
    """Lugar en gloria: prohibida tarjeta rectangular con borde."""
    errores = []
    if actor.get("marco_rectangular") or actor.get("tarjeta"):
        errores.append(f"gloria {actor.get('nombre','?')} con tarjeta rectangular")
    return {"ok": not errores, "errores": errores}


def puerta_qa(notas: list[float]) -> dict:
    if not notas:
        return {"promedio": 0, "veredicto": "BLOQUEADO", "errores": ["sin notas QA"]}
    promedio = round(sum(notas) / len(notas), 1)
    if min(notas) < 85 or promedio < 85:
        veredicto = "BLOQUEADO"
    elif promedio >= 90:
        veredicto = "ORO"
    else:
        veredicto = "MEJORAR"
    return {"promedio": promedio, "minima": min(notas), "veredicto": veredicto,
            "notas": list(notas)}


def recorte_impecable(png: str | pathlib.Path, tipo: str | None = None) -> dict:
    """Regla dura 30 dic: TODO impecable y TODO recortado.

    Rechaza pieza rectangular/tarjeta (alpha llena el bbox; personaje
    relleno >75%), bordes rectos (alpha opaco continuo >60% en un
    borde del bbox), cortado (alpha opaco pegado a borde superior o
    lateral de la imagen), borde blanco/halo, fantasma
    (semitransparente >18%) y recorte roto. Sin impecable no hay
    render: se cambia obra o Flow/HF declarado.
    """
    im = Image.open(png).convert("RGBA")
    alpha = im.getchannel("A")
    bbox = alpha.getbbox()
    errores = []
    if not bbox:
        return {"impecable": False, "errores": ["recorte vacio sin sujeto"]}
    x0, y0, x1, y1 = bbox
    recorte = im.crop(bbox)
    datos = list(recorte.getdata())
    total = len(datos)
    opacos = sum(1 for r, g, b, a in datos if a > 245)
    semi = sum(1 for r, g, b, a in datos if 10 < a <= 245)
    borde_blanco = sum(1 for r, g, b, a in datos
                       if 10 < a <= 245 and r > 235 and g > 235 and b > 235)
    relleno = opacos / total
    umbral_relleno = 0.75 if tipo == "personaje" else 0.92
    if relleno > umbral_relleno:
        errores.append(f"pieza rectangular/tarjeta: alpha llena {relleno:.0%} "
                       f"del bbox (max {umbral_relleno:.0%}"
                       f"{' personaje' if tipo == 'personaje' else ''})")
    if semi / total > 0.18:
        errores.append(f"fantasma: {semi/total:.0%} de masa semitransparente")
    # Bordes rectos: alpha opaco continuo en un borde del bbox = tarjeta
    # o mascara rectangular/ovalada recortada, no silueta de papel.
    alfa = alpha.crop(bbox)
    aw, ah = alfa.size
    pix_alfa = alfa.load()
    bordes = {
        "superior": sum(1 for x in range(aw) if pix_alfa[x, 0] > 245) / aw,
        "inferior": sum(1 for x in range(aw) if pix_alfa[x, ah - 1] > 245) / aw,
        "izquierdo": sum(1 for y in range(ah) if pix_alfa[0, y] > 245) / ah,
        "derecho": sum(1 for y in range(ah) if pix_alfa[aw - 1, y] > 245) / ah,
    }
    for lado, ratio in bordes.items():
        if ratio > 0.60:
            errores.append(f"borde recto {lado}: alpha opaco continuo "
                           f"{ratio:.0%} del borde (>60%), tarjeta/mascara")
    # Cortado: sujeto pegado a borde superior/lateral de la imagen
    # (cabeza o cuerpo cercenado por el encuadre de la obra).
    pegado = []
    if y0 <= 2 and bordes["superior"] > 0.10:
        pegado.append("superior")
    if x0 <= 2 and bordes["izquierdo"] > 0.10:
        pegado.append("izquierdo")
    if x1 >= im.width - 2 and bordes["derecho"] > 0.10:
        pegado.append("derecho")
    if pegado:
        errores.append("recorte cortado: alpha opaco pegado a borde "
                       + "/".join(pegado) + " de la imagen")
    if semi and borde_blanco / semi > 0.35:
        errores.append(f"borde blanco/halo: ratio {borde_blanco/semi:.2f}")
    # roto: componentes opacos separados (muestreo rejilla 200x200)
    chico = alpha.crop(bbox).resize((200, 200)).point(lambda v: 255 if v > 128 else 0)
    pix = chico.load(); vistos = set(); componentes = []
    for yy in range(200):
        for xx in range(200):
            if pix[xx, yy] and (xx, yy) not in vistos:
                pila, tam = [(xx, yy)], 0
                while pila:
                    cx, cy = pila.pop()
                    if (cx, cy) in vistos or not (0 <= cx < 200 and 0 <= cy < 200) or not pix[cx, cy]:
                        continue
                    vistos.add((cx, cy)); tam += 1
                    pila += [(cx+1, cy), (cx-1, cy), (cx, cy+1), (cx, cy-1)]
                componentes.append(tam)
    if componentes:
        mayor = max(componentes); resto = sum(componentes) - mayor
        if resto > 0.12 * sum(componentes):
            errores.append(f"recorte roto: {len(componentes)} fragmentos, resto {resto/sum(componentes):.0%}")
    return {"impecable": not errores, "errores": errores,
            "relleno_bbox": round(relleno, 3),
            "umbral_relleno": umbral_relleno,
            "bordes_rectos": {k: round(v, 3) for k, v in bordes.items()},
            "pegado_bordes": pegado,
            "semi_ratio": round(semi / total, 3),
            "componentes": len(componentes)}


def _es_piel(r, g, b):
    return 140 < r < 256 and 90 < g < 210 and 60 < b < 180 and 15 < r - g < 85 and r > b + 30


def qa_rostro_manos_vestuario(png, clase=None):
    """Gate medido personaje: rostro (cluster piel zona superior, sin
    corte en borde), manos (piel zona media-inferior en medio/cuerpo),
    vestuario (varianza de color bajo el rostro). No certifica identidad:
    eso sigue siendo contacto visual; bloquea recorte sin rostro,
    rostro cercenado, sin manos donde la clase las exige y vestuario
    plano de tarjeta."""
    im = Image.open(png).convert("RGBA")
    alpha = im.getchannel("A"); bbox = alpha.getbbox()
    if not bbox:
        return {"ok": False, "errores": ["sin sujeto"]}
    x0, y0, x1, y1 = bbox; w, h = x1 - x0, y1 - y0
    clase = clase or clasificar_recorte(png)["clase"]
    chico = im.crop(bbox).resize((200, 300))
    datos = list(chico.getdata())
    def piel_en(y_ini, y_fin):
        sel = [datos[y * 200 + x] for y in range(y_ini, y_fin)
               for x in range(200) if datos[y * 200 + x][3] > 200]
        return (sum(1 for r, g, b, a in sel if _es_piel(r, g, b))
                / max(1, len(sel)))
    rostro = piel_en(0, 105)          # 35% superior
    manos = piel_en(150, 285)         # zona media-inferior
    vest = [datos[y * 200 + x][:3] for y in range(105, 300)
            for x in range(200) if datos[y * 200 + x][3] > 200]
    media = [sum(c[i] for c in vest) / max(1, len(vest)) for i in range(3)]
    varianza = sum(sum((c[i] - media[i]) ** 2 for i in range(3))
                   for c in vest) / max(1, len(vest))
    errores = []
    if rostro < 0.015:
        errores.append(f"rostro no medible: piel zona superior {rostro:.1%}")
    # cabeza cercenada la cubre recorte_impecable (pegado a borde);
    # piel en fila superior da falso positivo en grabado sepia.
    if clase in ("cuerpo_completo", "medio_cuerpo") and manos < 0.004:
        errores.append(f"manos no medibles en {clase}: piel media-inferior {manos:.2%}")
    if varianza < 250:
        errores.append(f"vestuario plano sin textura: varianza {varianza:.0f}")
    return {"ok": not errores, "errores": errores, "clase": clase,
            "rostro_piel_ratio": round(rostro, 4),
            "manos_piel_ratio": round(manos, 4),
            "vestuario_varianza": round(varianza, 1)}
