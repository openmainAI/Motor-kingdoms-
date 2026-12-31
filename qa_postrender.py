#!/usr/bin/env python3
"""QA post-render Kingdoms: revisa frames reales del mp4 terminado.

No certifica geometria: extrae frames con ffmpeg y mide recurso presente
(zonas con varianza/senal), desface de entrada contra sincronizacion,
recorte limpio de inventario, integracion gloria (sombra de contacto:
oscuridad alrededor de la silueta), jerarquia protagonista, movimiento
continuo (diferencia entre frames), repeticion de fondo entre escenas y
cierre payoff (frame final distinto del anterior). Nota por escena y
promedio: >=90 oro, ninguna <85, bloqueo critico si falta recurso.
La nota geometrica previa entra como subnota, no certificacion.
"""
from __future__ import annotations
import json, pathlib, subprocess, tempfile
from PIL import Image, ImageStat
import urraca
import oleo_estricto


def _frame(mp4, t, destino):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", str(max(0, t)),
                    "-i", str(mp4), "-frames:v", "1", str(destino)],
                   check=True, capture_output=True)
    return Image.open(destino).convert("RGB")


def _hash_perceptual(im):
    g = im.convert("L").resize((16, 16))
    px = list(g.getdata()); media = sum(px) / len(px)
    return "".join("1" if p > media else "0" for p in px)


def _diff(a, b):
    pa = list(a.convert("L").resize((108, 192)).getdata())
    pb = list(b.convert("L").resize((108, 192)).getdata())
    return sum(abs(x - y) for x, y in zip(pa, pb)) / len(pa)


def _varianza_zona(im, caja):
    x = max(0, int(caja["x"])); y = max(0, int(caja["y"]))
    zona = im.crop((x, y, min(im.width, x + int(caja["ancho"])),
                    min(im.height, y + int(caja["alto"]))))
    return ImageStat.Stat(zona.convert("L")).stddev[0] if zona.width and zona.height else 0


def caja_rostro(caja: dict, clase: str | None = None) -> dict:
    """Zona facial por clase, misma que render: busto/sin clase
    40% alto 55% ancho; cuerpo_completo cabeza 12%; medio 25%."""
    clase = clase or caja.get("clase") or "busto"
    frac = {"cuerpo_completo": 0.12, "medio_cuerpo": 0.25}.get(clase, 0.40)
    return {"x": caja["x"] + caja["ancho"] * 0.225, "y": caja["y"],
            "ancho": caja["ancho"] * 0.55, "alto": caja["alto"] * frac}


def _intersecta(a: dict, b: dict) -> bool:
    return not (a["x"] + a["ancho"] <= b["x"] or b["x"] + b["ancho"] <= a["x"]
                or a["y"] + a["alto"] <= b["y"] or b["y"] + b["alto"] <= a["y"])


def inspeccion_temporal_rostro(trazabilidad: list) -> dict:
    """Inspeccion frame a frame (no frame muestra): BLOQUEADO si un
    objeto intersecta la caja facial de cualquier personaje en
    cualquier instante, aunque la invasion sea transitoria."""
    invasiones = []
    for fr in trazabilidad or []:
        for obj in fr.get("objetos", []):
            for per in fr.get("personajes", []):
                rostro = per.get("rostro") or caja_rostro(per["caja"])
                if _intersecta(obj["caja"], rostro):
                    invasiones.append({
                        "t": fr.get("t"), "escena": fr.get("escena"),
                        "objeto": obj["nombre"], "personaje": per["nombre"],
                        "caja_objeto": obj["caja"], "caja_rostro": rostro, "fase": obj.get("fase")})
    return {"ok": not invasiones,
            "frames_inspeccionados": len(trazabilidad or []),
            "invasiones": invasiones,
            "total_invasiones": len(invasiones)}


def _area_interseccion(a: dict, b: dict) -> float:
    x = max(0, min(a["x"] + a["ancho"], b["x"] + b["ancho"])
            - max(a["x"], b["x"]))
    y = max(0, min(a["y"] + a["alto"], b["y"] + b["alto"])
            - max(a["y"], b["y"]))
    return x * y


def detectar_objetos_sobre_cuerpos(trazabilidad: list,
                                   umbral: float = 0.35) -> dict:
    """Objeto pegado sobre el cuerpo: interseccion caja objeto/caja
    personaje > umbral del area del objeto, en cualquier frame."""
    invasiones = []
    for fr in trazabilidad or []:
        for obj in fr.get("objetos", []):
            area_obj = max(1, obj["caja"]["ancho"] * obj["caja"]["alto"])
            for per in fr.get("personajes", []):
                ratio = _area_interseccion(obj["caja"], per["caja"]) / area_obj
                if ratio > umbral:
                    invasiones.append({
                        "t": fr.get("t"), "escena": fr.get("escena"),
                        "objeto": obj["nombre"], "personaje": per["nombre"],
                        "ratio_sobre_cuerpo": round(ratio, 3),
                        "caja_objeto": obj["caja"],
                        "caja_personaje": per["caja"]})
    return {"ok": not invasiones, "umbral": umbral,
            "frames_inspeccionados": len(trazabilidad or []),
            "invasiones": invasiones,
            "total_invasiones": len(invasiones)}


def detectar_duplicados(trazabilidad: list, inventory: dict | None = None) -> dict:
    """Mismo nombre/asset 2+ cajas en una escena, o protagonista
    tambien como fondo (retrato fondo + personaje encima)."""
    duplicados = []
    assets_personaje = {}
    for res in (inventory or {}).get("resources", {}).values():
        if res.get("tipo") == "personaje":
            for campo in ("asset", "original"):
                if res.get(campo):
                    assets_personaje[str(res[campo])] = res.get("nombre")
    for esc, fondo in ((inventory or {}).get("fondos_por_escena")
                       or {}).items():
        if isinstance(fondo, dict) and str(fondo.get("path") or "") \
                in assets_personaje:
            duplicados.append({
                "escena": esc, "tipo": "protagonista_en_fondo",
                "nombre": assets_personaje[str(fondo.get("path"))],
                "asset": fondo.get("path")})
    for fr in trazabilidad or []:
        cajas = []
        for grupo in ("personajes", "objetos", "gloria"):
            for item in fr.get(grupo, []):
                cajas.append((item.get("nombre"),
                              item.get("asset") or item.get("ruta"),
                              grupo))
        for clave, indice in (("nombre", 0), ("asset", 1)):
            conteo = {}
            for caja in cajas:
                if caja[indice]:
                    conteo[caja[indice]] = conteo.get(caja[indice], 0) + 1
            for valor, n in conteo.items():
                if n >= 2:
                    duplicados.append({
                        "t": fr.get("t"), "escena": fr.get("escena"),
                        "tipo": f"{clave}_duplicado", clave: valor,
                        "cajas": n})
        fondo = fr.get("fondo")
        if fondo and str(fondo) in assets_personaje:
            duplicados.append({
                "t": fr.get("t"), "escena": fr.get("escena"),
                "tipo": "protagonista_en_fondo",
                "nombre": assets_personaje[str(fondo)], "asset": fondo})
    # Un duplicado por escena/tipo/valor, no por frame.
    vistos, unicos = set(), []
    for d in duplicados:
        clave = (str(d.get("escena")), d["tipo"],
                 d.get("nombre") or d.get("asset"))
        if clave not in vistos:
            vistos.add(clave)
            unicos.append(d)
    return {"ok": not unicos, "duplicados": unicos,
            "total_duplicados": len(unicos)}


TITULO_MARGEN_X = 40
TITULO_Y_MIN, TITULO_Y_MAX = 40, 340


def validar_titulo_zona_segura(titulo, personajes: list | None = None) -> dict:
    """Titulo en zona segura: margenes laterales/superior, banda
    superior y nunca sobre una cara."""
    caja = titulo.get("caja") if isinstance(titulo, dict) else titulo
    if not caja:
        return {"ok": True, "errores": []}
    errores = []
    if caja["x"] < TITULO_MARGEN_X or \
            caja["x"] + caja["ancho"] > 1080 - TITULO_MARGEN_X:
        errores.append(f"titulo fuera de margen lateral x={caja['x']} "
                       f"ancho={caja['ancho']} (margen {TITULO_MARGEN_X}px)")
    if caja["y"] < TITULO_Y_MIN or caja["y"] + caja["alto"] > TITULO_Y_MAX:
        errores.append(f"titulo fuera de banda superior segura "
                       f"y={caja['y']} alto={caja['alto']}")
    for per in personajes or []:
        rostro = per.get("rostro") or caja_rostro(per["caja"])
        if _intersecta(caja, rostro):
            errores.append(f"titulo sobre cara de {per.get('nombre')}")
    return {"ok": not errores, "errores": errores, "caja": caja}


def detectar_titulos_fuera_zona_segura(trazabilidad: list) -> dict:
    violaciones = []
    for fr in trazabilidad or []:
        if fr.get("titulo"):
            r = validar_titulo_zona_segura(fr["titulo"],
                                           fr.get("personajes", []))
            for error in r["errores"]:
                violaciones.append({"t": fr.get("t"),
                                    "escena": fr.get("escena"),
                                    "error": error})
    vistos, unicos = set(), []
    for v in violaciones:
        clave = (str(v["escena"]), v["error"])
        if clave not in vistos:
            vistos.add(clave)
            unicos.append(v)
    return {"ok": not unicos, "violaciones": unicos,
            "total_violaciones": len(unicos)}


def medir_ancho_visible_alpha(im_rgba, x: float, y: float,
                              umbral: int = 16, ancho_canvas: int = 1080) -> dict:
    """Ancho visible REAL medido sobre pixeles: bbox del canal alfa
    (>umbral) de la capa ya redimensionada, desplazado a su posicion
    en el frame final y recortado al lienzo. No es el ancho declarado
    del asset: margenes transparentes y recorte de borde descuentan."""
    alfa = im_rgba.getchannel("A").point(lambda v: 255 if v > umbral else 0)
    bbox = alfa.getbbox()
    if not bbox:
        return {"ancho_visible_px": 0, "caja_visible": None}
    x0 = max(0, round(x + bbox[0])); x1 = min(ancho_canvas, round(x + bbox[2]))
    caja = {"x": x0, "y": round(y + bbox[1]),
            "ancho": max(0, x1 - x0), "alto": bbox[3] - bbox[1]}
    return {"ancho_visible_px": caja["ancho"], "caja_visible": caja}


def medir_gloria_trazabilidad(trazabilidad: list) -> dict:
    """Gloria medida por escena desde la trazabilidad de pixeles alfa
    de cada frame: maximo y mediana del ancho visible, en px y %."""
    por_escena: dict = {}
    for fr in trazabilidad or []:
        for g in fr.get("gloria", []):
            por_escena.setdefault(fr["escena"], []).append(g)
    resultado = {}
    for escena, muestras in por_escena.items():
        anchos = sorted(m["ancho_visible_px"] for m in muestras)
        maximo = anchos[-1]
        mediana = anchos[len(anchos) // 2]
        resultado[escena] = {
            "lugar": muestras[0]["nombre"],
            "frames_medidos": len(muestras),
            "ancho_visible_max_px": maximo,
            "ancho_visible_mediana_px": mediana,
            "ocupacion_max_pct": round(maximo / 1080 * 100, 1),
            "ocupacion_mediana_pct": round(mediana / 1080 * 100, 1),
            "metodo": "bbox alfa>16 de la capa gloria redimensionada, "
                      "recortado al lienzo 1080, por frame"}
    return resultado


def escena_con_intencion(escena: dict, plan_escena: dict | None = None) -> dict:
    """Ningun plano se resuelve solo con personaje grande y fondo
    bonito: exige composicion (capas), profundidad (lugar/objeto o
    complementario), intencion (obligatorios con funcion), detalle y
    evolucion (animacion/keyframes/evolucion protagonista)."""
    actores = escena.get("actores", [])
    tipos = {a["tipo"] for a in actores}
    plan = plan_escena or {}
    chequeos = {
        "composicion_capas": len(tipos & {"personaje", "lugar", "objeto", "titulo"}) >= 3,
        "profundidad": bool(tipos & {"lugar", "objeto"}) or bool(plan.get("complementarios")),
        "intencion": bool(plan.get("obligatorios")) and all(
            o.get("funcion") for o in plan["obligatorios"]),
        "detalle": bool(tipos & {"objeto", "lugar"}) or bool(plan.get("complementarios")),
        "evolucion": bool(plan.get("evolucion_protagonista")) or any(
            a.get("animacion") or a.get("keyframes") for a in actores),
    }
    return {"ok": all(chequeos.values()), "chequeos": chequeos,
            "faltan": [k for k, v in chequeos.items() if not v]}


def evaluar_mp4(mp4, timeline, sincronizacion, inventory, base,
                nota_geometrica=None, trazabilidad=None) -> dict:
    # Inspeccion temporal rostro + gloria medida en pixeles: sin
    # trazabilidad frame a frame no se certifica ninguna de las dos.
    temporal_rostro = inspeccion_temporal_rostro(trazabilidad)
    gloria_medida = medir_gloria_trazabilidad(trazabilidad)
    sobre_cuerpos = detectar_objetos_sobre_cuerpos(trazabilidad)
    duplicados = detectar_duplicados(trazabilidad, inventory)
    titulos_zona = detectar_titulos_fuera_zona_segura(trazabilidad)
    base = pathlib.Path(base)
    entradas = {(a["escena"], a["entidad"]): a for a in sincronizacion.get("apariciones", [])}
    plan_path = base / "plan-visual.json"
    plan_escenas = {}
    if plan_path.exists():
        try:
            plan_escenas = {e["escena"]: e for e in
                            json.loads(plan_path.read_text(encoding="utf-8")).get("escenas", [])}
        except Exception:
            plan_escenas = {}
    escenas_qa, bloqueos = [], []
    primera_vista = set()
    with tempfile.TemporaryDirectory(dir=pathlib.Path.home() / "workspace/tmp-render") as td:
        td = pathlib.Path(td)
        hashes = []
        for idx, e in enumerate(timeline["escenas"]):
            nota, errores, avisos = 100, [], []
            t_mid = (e["inicio"] + e["fin"]) / 2
            frame = _frame(mp4, t_mid, td / f"e{idx}.jpg")
            frame_b = _frame(mp4, min(e["fin"] - 0.05, t_mid + 0.5), td / f"e{idx}b.jpg")
            hashes.append(_hash_perceptual(frame))
            # movimiento continuo
            mov = _diff(frame, frame_b)
            if mov < 0.35:
                errores.append(f"movimiento casi nulo entre frames diff={mov:.2f}")
                nota -= 15
            # recurso obligatorio presente: zona del actor con senal en frame
            for actor in e["actores"]:
                if actor["tipo"] not in ("personaje", "lugar", "objeto"):
                    continue
                var = _varianza_zona(frame, actor["pos"])
                if var < 4:
                    errores.append(f"recurso {actor['nombre']} sin senal en frame (var={var:.1f})")
                    nota -= 30
                    bloqueos.append(f"escena {idx}: falta recurso {actor['nombre']}")
                # desface de entrada
                ap = entradas.get((idx, actor["nombre"]))
                if not actor.get("llamado_en_escena"):
                    continue  # presencia de fondo, no llamada en esta escena
                if ap is None or ap.get("entrada_visual") is None:
                    errores.append(f"{actor['nombre']} sin tiempo de entrada sincronizado")
                    nota -= 20
                    bloqueos.append(f"escena {idx}: {actor['nombre']} sin sincronizar")
                elif ap.get("inicio_voz") is not None:
                    desface = abs(ap["entrada_visual"] - ap["inicio_voz"])
                    if desface > 0.35:
                        avisos.append(f"desface {actor['nombre']} {desface:.2f}s")
                        nota -= 8
                    # aparicion REAL en el mp4: diff de zona entre
                    # justo antes y justo despues de la entrada
                    # sincronizada, no solo comparar registros.
                    # Excepcion declarada: protagonista hook escena 0
                    # presente desde t=0 base Urraca.
                    clave_vista = actor["nombre"]
                    if clave_vista not in primera_vista:
                        primera_vista.add(clave_vista)
                        entrada = ap["entrada_visual"]
                        if entrada > 0.4 and not (idx == 0 and actor["tipo"] == "personaje"):
                            antes = _frame(mp4, entrada - 0.3, td / f"ap{idx}a.jpg")
                            despues = _frame(mp4, entrada + 0.45, td / f"ap{idx}b.jpg")
                            caja = actor["pos"]
                            zona_a = antes.crop((max(0,int(caja["x"])), max(0,int(caja["y"])),
                                                 min(1080,int(caja["x"]+caja["ancho"])),
                                                 min(1920,int(caja["y"]+caja["alto"]))))
                            zona_b = despues.crop((max(0,int(caja["x"])), max(0,int(caja["y"])),
                                                   min(1080,int(caja["x"]+caja["ancho"])),
                                                   min(1920,int(caja["y"]+caja["alto"]))))
                            diff_ap = _diff(zona_a, zona_b) if zona_a.width and zona_a.height else 0
                            avisos.append(f"aparicion_real {actor['nombre']} "
                                          f"diff_zona={diff_ap:.2f} en {entrada:.2f}s")
                            if diff_ap < 1.2:
                                errores.append(
                                    f"{actor['nombre']} no aparece de forma "
                                    f"medible en frame al entrar {entrada:.2f}s "
                                    f"(diff zona {diff_ap:.2f})")
                                nota -= 20
                                bloqueos.append(
                                    f"escena {idx}: {actor['nombre']} sin "
                                    "aparicion real en mp4")
            # jerarquia: protagonista zona central con senal dominante
            personajes = [a for a in e["actores"] if a["tipo"] == "personaje"]
            if personajes:
                prota = personajes[0]
                if prota["pos"]["alto"] / 1920 < 0.55:
                    avisos.append("protagonista chico en jerarquia")
                    nota -= 8
            # integracion gloria: sombra de contacto = oscuridad bajo la silueta
            for actor in e["actores"]:
                if actor["tipo"] == "lugar":
                    caja = dict(actor["pos"]); caja["y"] = min(1750, caja["y"] + caja["alto"] // 2)
                    caja["alto"] = 120
                    media = ImageStat.Stat(frame.crop(
                        (max(0, int(caja["x"])), int(caja["y"]),
                         min(1080, int(caja["x"] + caja["ancho"])),
                         min(1920, int(caja["y"] + caja["alto"])))).convert("L")).mean[0] \
                        if caja["ancho"] > 0 else 255
                    if media > 200:
                        avisos.append(f"gloria {actor['nombre']} sin sombra de contacto, riesgo pegatina")
                        nota -= 6
            # repeticion fondo/frame contra escena anterior
            if idx and hashes[idx] == hashes[idx - 1]:
                errores.append("frame identico a escena anterior: repeticion sin justificar")
                nota -= 15
            if idx == len(timeline["escenas"]) - 1 and idx:
                if _diff(frame, _frame(mp4, timeline["escenas"][idx - 1]["inicio"] + 0.5,
                                       td / "prev.jpg")) < 2.0:
                    avisos.append("cierre payoff debil: frame final parecido al anterior")
                    nota -= 8
            hsv = frame.convert("HSV").resize((54, 96))
            px = list(hsv.getdata())
            sat = round(sum(v[1] for v in px) / len(px) / 255, 3)
            bri = round(sum(v[2] for v in px) / len(px) / 255, 3)
            senales = oleo_estricto.senales_visuales(frame)
            if senales["azul_digital_extremo"]:
                errores.append(f"fondo azul digital extremo ratio={senales['azul_digital_ratio']}")
                bloqueos.append(f"escena {idx}: fondo azul digital extremo")
                nota -= 20
            if sat < 0.15:
                errores.append(f"fondo lavado: saturacion {sat} < 0.15, "
                               "puerta fondo vivido bloquea")
                bloqueos.append(f"escena {idx}: fondo lavado saturacion {sat}")
                nota -= 20
            elif sat < 0.22:
                avisos.append(f"fondo poco vivido: saturacion {sat}")
                nota -= 6
            intencion = escena_con_intencion(e, plan_escenas.get(idx))
            if not intencion["ok"]:
                avisos.append("escena sin intencion completa: falta "
                              + ", ".join(intencion["faltan"]))
                nota = min(nota, 89)
            lugares = [a["nombre"] for a in e["actores"]
                       if a["tipo"] == "lugar" and a.get("llamado_en_escena")]
            # invasion rostro en ESTA escena (cualquier frame): bloqueo
            invasiones_escena = [i for i in temporal_rostro["invasiones"]
                                 if i["escena"] == idx]
            if invasiones_escena:
                primera = invasiones_escena[0]
                errores.append(
                    f"objeto {primera['objeto']} invade rostro de "
                    f"{primera['personaje']} en {len(invasiones_escena)} "
                    f"frames (primero t={primera['t']}s): BLOQUEADO")
                bloqueos.append(
                    f"escena {idx}: {primera['objeto']} sobre rostro de "
                    f"{primera['personaje']} x{len(invasiones_escena)} frames")
                nota = min(nota, 40)
            if any(a["tipo"] == "objeto" and a.get("llamado_en_escena")
                   for a in e["actores"]) and not trazabilidad:
                errores.append("objeto sin inspeccion temporal frame a "
                               "frame: rostro no certificado")
                bloqueos.append(f"escena {idx}: sin trazabilidad temporal")
                nota = min(nota, 40)
            # gloria MEDIDA en pixeles, nunca declarada
            medicion = gloria_medida.get(idx)
            if lugares and medicion is None:
                errores.append("gloria sin medicion de pixeles en frame "
                               "final: ancho declarado no certifica")
                bloqueos.append(f"escena {idx}: gloria sin medir")
                nota = min(nota, 40)
            elif medicion and medicion["ancho_visible_max_px"] < 821:
                errores.append(
                    f"gloria medida {medicion['ancho_visible_max_px']}px "
                    f"({medicion['ocupacion_max_pct']}%) < 821px (76%)")
                bloqueos.append(f"escena {idx}: gloria medida chica")
                nota = min(nota, 60)
            escenas_qa.append({"escena": idx, "nota": max(0, nota),
                               "errores": errores, "avisos": avisos,
                               "movimiento_diff": round(mov, 2),
                               "saturacion_media": sat, "brillo_medio": bri,
                               "gloria_ancho_px": (medicion["ancho_visible_max_px"]
                                                   if medicion else None),
                               "gloria_ocupacion_ancho_pct": (medicion["ocupacion_max_pct"]
                                                              if medicion else None),
                               "gloria_medicion": medicion,
                               "invasiones_rostro_frames": len(invasiones_escena),
                               "intencion_escena": intencion,
                               "gloria_lugares": lugares,
                               "senales_oleo": senales})
    # Objetos sobre cuerpos / duplicados / titulo zona segura: la
    # geometria bonita no certifica si el frame trae estos defectos.
    if trazabilidad:
        escenas_malas = set()
        for inv in sobre_cuerpos["invasiones"]:
            escenas_malas.add(inv["escena"])
            bloqueos.append(
                f"escena {inv['escena']}: objeto {inv['objeto']} sobre "
                f"cuerpo de {inv['personaje']} "
                f"({inv['ratio_sobre_cuerpo']:.0%} del objeto)")
        for dup in duplicados["duplicados"]:
            try:
                escenas_malas.add(int(dup["escena"]))
            except (TypeError, ValueError):
                pass
            bloqueos.append(f"escena {dup['escena']}: duplicado "
                            f"{dup['tipo']} {dup.get('nombre') or dup.get('asset')}")
        for vio in titulos_zona["violaciones"]:
            escenas_malas.add(vio["escena"])
            bloqueos.append(f"escena {vio['escena']}: {vio['error']}")
        bloqueos = list(dict.fromkeys(bloqueos))
        for escena_qa in escenas_qa:
            if escena_qa["escena"] in escenas_malas:
                escena_qa["nota"] = min(escena_qa["nota"], 40)
    # puerta oleo estricto sobre inventario + senales visuales por frame
    plan_llega = qa_plan_llega_mp4(
        {"escenas": list(plan_escenas.values())}, trazabilidad) \
        if plan_escenas else {"ok": False, "bloqueos": ["sin plan-visual"], "detalle": {}}
    bloqueos += [f"plan no llega a mp4: {b}" for b in plan_llega["bloqueos"]]
    oleo_errores = oleo_estricto.validar_inventario(inventory, base=base, exigir_contrato=True)
    bloqueos += [f"oleo estricto: {e}" for e in oleo_errores]
    # recorte limpio inventario
    recortes = {}
    for res in inventory.get("resources", {}).values():
        ruta = base / res["asset"]
        if ruta.suffix.lower() == ".png" and ruta.exists():
            recortes[res["nombre"]] = urraca.recorte_impecable(
                ruta, tipo=res.get("tipo"))["impecable"]
    if not all(recortes.values()):
        bloqueos.append("recorte no impecable en inventario")
    notas = [e["nota"] for e in escenas_qa]
    promedio = round(sum(notas) / len(notas), 1) if notas else 0
    veredicto = "BLOQUEADO" if bloqueos or (notas and min(notas) < 85) else \
        ("ORO" if promedio >= 90 else "MEJORAR")
    return {"notas_por_escena": notas, "promedio": promedio,
            "minima": min(notas) if notas else 0, "veredicto": veredicto,
            "bloqueos_criticos": bloqueos, "escenas": escenas_qa,
            "recortes_impecables": recortes,
            "inspeccion_temporal_rostro": {
                "ok": temporal_rostro["ok"],
                "frames_inspeccionados": temporal_rostro["frames_inspeccionados"],
                "total_invasiones": temporal_rostro["total_invasiones"],
                "invasiones": temporal_rostro["invasiones"][:20]},
            "gloria_medida_por_escena": {str(k): v for k, v in gloria_medida.items()},
            "objetos_sobre_cuerpos": {
                "ok": sobre_cuerpos["ok"],
                "total_invasiones": sobre_cuerpos["total_invasiones"],
                "invasiones": sobre_cuerpos["invasiones"][:20]},
            "duplicados": duplicados,
            "titulos_zona_segura": titulos_zona,
            "oleo_estricto_errores": oleo_errores,
            "plan_llega_mp4": plan_llega,
            "nota_geometrica_subnota": nota_geometrica}

def qa_semantico(plan: dict, sincronizacion: dict | None = None) -> dict:
    """QA de significado: correspondencia narracion-imagen por escena.
    Bloquea: elemento necesario sin recurso ni solicitud Flow, mapa sin
    acontecimiento territorial, encuadre que no corresponde a la accion,
    desincronizacion declarada. Sin creditos: pura logica sobre el plan."""
    bloqueos, notas = [], []
    sync = sincronizacion or {}
    if sync.get("estado") == "INCIERTO":
        bloqueos.append("desincronizacion: sincronizador INCIERTO")
    for esc in plan.get("escenas", []):
        sem, direc = esc.get("semantica", {}), esc.get("direccion", {})
        nota = 100
        for r in esc.get("recursos", []):
            if r.get("estado") not in ("en_inventario_oleo",
                                       "solicitar_flow_declarado"):
                bloqueos.append(f"escena {esc['escena']}: {r.get('entidad')} "
                                "sin recurso ni solicitud Flow")
                nota -= 30
        if direc.get("cartografia", {}).get("usar") and not sem.get(
                "cartografia", {}).get("usar"):
            bloqueos.append(f"escena {esc['escena']}: mapa decorativo/falso")
            nota -= 40
        acciones = sem.get("que_sucede", [])
        if "entrega" in acciones and "detalle" not in direc.get("encuadre",""):
            bloqueos.append(f"escena {esc['escena']}: entrega sin detalle del objeto")
            nota -= 25
        if "batalla" in acciones and direc.get("encuadre") != "plano_general_accion":
            bloqueos.append(f"escena {esc['escena']}: batalla sin plano de accion")
            nota -= 25
        notas.append(max(0, nota))
    promedio = round(sum(notas) / len(notas), 1) if notas else 0
    ok = not bloqueos and promedio >= 90 and all(n >= 85 for n in notas)
    return {"ok": ok, "promedio": promedio, "notas": notas,
            "bloqueos": bloqueos,
            "veredicto": "ORO" if ok else "BLOQUEADO"}


def qa_plan_llega_mp4(plan: dict, trazabilidad: list) -> dict:
    """El plan semantico debe llegar al mp4: encuadre trazado por
    frame igual al plan y composicion medida acorde (primer plano
    protagonista grande, general chico, detalle objeto grande).
    Sin trazabilidad o encuadre distinto: BLOQUEADO."""
    bloqueos, detalle = [], {}
    por_escena = {}
    for fr in trazabilidad or []:
        por_escena.setdefault(fr.get("escena"), []).append(fr)
    for esc in plan.get("escenas", []):
        idx = esc["escena"]
        enc_plan = esc.get("direccion", {}).get("encuadre")
        frames = por_escena.get(idx, [])
        if not frames:
            bloqueos.append(f"escena {idx}: plan {enc_plan} sin frames "
                            "trazados, no llego al mp4")
            continue
        encs = {f.get("encuadre_plan") for f in frames}
        if encs != {enc_plan}:
            bloqueos.append(f"escena {idx}: encuadre plan {enc_plan} != "
                            f"render {sorted(str(e) for e in encs)}")
        prota = max(f.get("composicion", {}).get("protagonista_alto_px", 0)
                    for f in frames)
        objeto = max(f.get("composicion", {}).get("objeto_alto_px", 0)
                     for f in frames)
        detalle[idx] = {"encuadre": enc_plan, "frames": len(frames),
                        "protagonista_alto_px": prota,
                        "objeto_alto_px": objeto}
        if enc_plan and enc_plan.startswith("primer_plano") and prota < 1050:
            bloqueos.append(f"escena {idx}: primer plano sin protagonista "
                            f"grande medido ({prota}px)")
        if enc_plan == "plano_general_accion" and prota > 1050:
            bloqueos.append(f"escena {idx}: plano general con protagonista "
                            f"monumental ({prota}px), no es general")
        if enc_plan and enc_plan.startswith("detalle_objeto") and objeto                 and objeto < 650:
            bloqueos.append(f"escena {idx}: detalle sin objeto grande "
                            f"medido ({objeto}px)")
    return {"ok": not bloqueos, "bloqueos": bloqueos, "detalle": detalle,
            "veredicto": "ORO" if not bloqueos else "BLOQUEADO"}
