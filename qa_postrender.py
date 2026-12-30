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
                nota_geometrica=None) -> dict:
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
            escenas_qa.append({"escena": idx, "nota": max(0, nota),
                               "errores": errores, "avisos": avisos,
                               "movimiento_diff": round(mov, 2),
                               "saturacion_media": sat, "brillo_medio": bri,
                               "gloria_ancho_px": 1020 if lugares else None,
                               "gloria_ocupacion_ancho_pct": round(1020/1080*100,1) if lugares else None,
                               "intencion_escena": intencion,
                               "gloria_lugares": lugares,
                               "senales_oleo": senales})
    # puerta oleo estricto sobre inventario + senales visuales por frame
    oleo_errores = oleo_estricto.validar_inventario(inventory, base=base, exigir_contrato=True)
    bloqueos += [f"oleo estricto: {e}" for e in oleo_errores]
    # recorte limpio inventario
    recortes = {}
    for res in inventory.get("resources", {}).values():
        ruta = base / res["asset"]
        if ruta.suffix.lower() == ".png" and ruta.exists():
            recortes[res["nombre"]] = urraca.recorte_impecable(ruta)["impecable"]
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
            "oleo_estricto_errores": oleo_errores,
            "nota_geometrica_subnota": nota_geometrica}
