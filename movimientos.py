#!/usr/bin/env python3
"""Biblioteca M1-M12 Kingdoms: catalogo de capacidades del director.

No son 12 efectos obligatorios ni aislados: el director selecciona por
acontecimiento/narracion/personajes/objetos/composicion, el compositor
(render) consume los parametros en cada frame y QA verifica en la
trazabilidad que lo seleccionado se ejecuto. v03 dorado manda: mecanica
de laboratorio, nunca estilo v9 (sin pergamino, sin caja negra, sin
borde blanco, todo recortado, fondo Flow vacio oleo).
Reglas: movimiento motivado por el acontecimiento; nunca degradar
composicion (rostros/objetos completos, sin encimes); variacion con
continuidad (presentacion->conflicto->escalada->resolucion).
"""
from __future__ import annotations
import math

CATALOGO = {
 "M1": {"nombre": "hook_completo_frame0_spring", "funcion": "entrada",
        "params": {"spring_damping": 14, "dur_s": 0.6, "escala_desde": 0.92}},
 "M2": {"nombre": "parallax_capas", "funcion": "profundidad",
        "params": {"factores": {"fondo": 0.3, "gloria": 0.6,
                                "personaje": 1.0, "objeto": 1.3},
                   "amplitud_px": 26}},
 "M3": {"nombre": "camara_push_in_continuo", "funcion": "camara",
        "params": {"zoom_desde": 1.0, "zoom_hasta": 1.07}},
 "M4": {"nombre": "novedad_ritmo_punch", "funcion": "ritmo",
        "params": {"novedad_cada_s": 2.5, "punch": 1.18}},
 "M5": {"nombre": "objeto_al_nombrar_pulso", "funcion": "sincronizacion",
        "params": {"pulso_s": 0.85, "escala_pulso": 1.07, "salto_px": -26,
                   "desface_max_s": 0.2}},
 "M6": {"nombre": "desplazamiento_protagonista_rival", "funcion": "composicion",
        "params": {"prota_solo_pct": 70, "dos_personajes_pct": 57}},
 "M7": {"nombre": "gloria_lugar_monumental", "funcion": "composicion",
        "params": {"ancho_min_px": 821, "detras_protagonista": True}},
 "M8": {"nombre": "whip_zoom_transicion", "funcion": "transicion",
        "params": {"dur_s": 0.28, "zoom": 1.22, "max_por_pieza": 2}},
 "M9": {"nombre": "atmosfera_luz_brasas", "funcion": "atmosfera",
        "params": {"particulas": 45, "alpha_luz": 42}},
 "M10": {"nombre": "cierre_binaria", "funcion": "cierre",
         "params": {"pregunta_dos_bandos": True}},
 "M11": {"nombre": "recorte_limpio", "funcion": "integridad",
         "params": {"modelo": "u2net_human_seg/isnet", "umbral_alpha": True,
                    "erosion": True, "borde_blanco": False}},
 "M12": {"nombre": "rehook_temprano", "funcion": "atencion",
         "params": {"ventana_s": [0, 2], "segunda_llamada_s": [2, 5]}},
}

_GUERRA = ("batalla", "guerra", "asedio", "cercada", "ataca", "carga")
_CIERRE = ("?", "decides", "comenta", "bando")


def seleccionar(escena_idx: int, total: int, voz: str, llamadas: list,
                semantica: dict | None = None) -> list[dict]:
    """Seleccion por acontecimiento. Cada movimiento lleva motivo
    narrativo; sin motivo no se selecciona."""
    voz_l = (voz or "").lower()
    tipos = [c.get("tipo") for c in (llamadas or [])]
    personajes = tipos.count("personaje")
    objetos = tipos.count("objeto")
    lugares = tipos.count("lugar")
    acciones = (semantica or {}).get("que_sucede", [])
    sel = []

    def add(mid, motivo):
        sel.append({"id": mid, **CATALOGO[mid], "motivo": motivo})

    if escena_idx == 0:
        add("M1", "hook: protagonista, gloria y titulo completos frame 0")
        add("M12", "rehook temprano: segunda llamada en 2-5 s")
    # Profundidad/camara: teatro de capas siempre que haya capas reales
    if lugares or personajes >= 2:
        add("M2", "capas fondo/gloria/personajes con profundidad")
    add("M3", "camara continua sobre el acontecimiento, nunca plano muerto")
    if escena_idx > 0:
        add("M4", "novedad visual 2-3 s: entrada/punch en palabra clave")
    if objetos:
        add("M5", "objeto nombrado entra y pulsa en su palabra")
    if personajes >= 2:
        add("M6", "rival entra, protagonista se desplaza sin encime")
    if lugares:
        add("M7", "lugar nombrado en gloria monumental detras")
    # Whip solo en cambio de acto (mitad) o salida de hook, max 2/pieza
    if escena_idx in (1, total // 2) and total >= 5:
        add("M8", "transicion motivada de acto dentro del teatro")
    if any(p in voz_l for p in _GUERRA) or "batalla" in acciones:
        add("M9", "atmosfera de guerra/asedio sin tapar caras")
    if escena_idx == total - 1 and any(p in voz_l for p in _CIERRE):
        add("M10", "cierre binaria que pide el guion, bucle")
    add("M11", "todo recortado silueta limpia v03, sin tarjeta ni halo")
    return sel


def parametros_frame(seleccion: list[dict], t_local: float, dur: float,
                     escena_idx: int = 0) -> dict:
    """Parametros que render CONSUME en el frame. Determinista."""
    ids = {m["id"] for m in seleccion}
    p = min(1.0, t_local / dur) if dur else 0.0
    # Parallax de camara: desplazamiento monotono pequeno por
    # profundidad (push-in), nunca ida/vuelta oscilante en reposo.
    cam = p
    out = {"ids": sorted(ids), "p": round(p, 4)}
    if "M1" in ids:
        x = min(1.0, t_local / 0.6)
        out["hook_spring"] = round(1 - math.exp(-6 * x), 4)  # amortiguado, sin rebote
    if "M2" in ids:
        amp = CATALOGO["M2"]["params"]["amplitud_px"] * cam
        out["parallax_px"] = {k: round(amp * v, 1) for k, v in
                              CATALOGO["M2"]["params"]["factores"].items()}
    if "M3" in ids:
        out["camara_zoom"] = round(1.0 + 0.07 * (p * p * (3 - 2 * p)), 4)
    if "M4" in ids:
        # punch en la novedad (inicio de escena / palabra clave)
        out["punch"] = round(1 + 0.18 * math.exp(-((t_local - 0.35) ** 2) / 0.06), 4)
    if "M5" in ids:
        dt = t_local
        out["pulso_objeto"] = round(
            1 + 0.07 * math.sin(min(dt / 0.85, 1) * math.pi), 4) if dt < 0.85 else 1.0
    if "M6" in ids:
        out["desplazamiento_px"] = round(120 * min(1.0, t_local / 0.65))
    if "M7" in ids:
        out["gloria_ancho_min_px"] = CATALOGO["M7"]["params"]["ancho_min_px"]
    if "M8" in ids:
        out["whip_zoom"] = round(1 + 0.22 * math.exp(-(t_local ** 2) / 0.02), 4)
    if "M9" in ids:
        out["atmosfera"] = {"particulas": 45,
                            "luz_x": round(-200 + 1480 * p)}
    if "M10" in ids:
        out["cierre_binaria"] = True
    if "M11" in ids:
        out["recorte_limpio_gate"] = True
    if "M12" in ids:
        out["rehook"] = round(1 + 0.028 * math.exp(-((t_local - 2.5) ** 2) / 0.5), 4)
    return out


def validar_seleccion(seleccion: list[dict]) -> list[str]:
    errores = []
    for m in seleccion:
        if m["id"] not in CATALOGO:
            errores.append(f"movimiento desconocido {m['id']}")
        if not m.get("motivo"):
            errores.append(f"{m['id']} sin motivacion narrativa")
        if m["id"] == "M11" and m["params"].get("borde_blanco"):
            errores.append("M11 borde blanco rompe v03")
    ids = [m["id"] for m in seleccion]
    if len(ids) != len(set(ids)):
        errores.append("movimiento duplicado en escena")
    return errores


# P1 GPT: QA de movimiento MEDIDO, no solo "hubo movimiento".
# Reposo (tras entrada 1.2 s, sin M4/M6/M12 que lo justifiquen):
# personaje estable. Velocidad/escala por frame acotadas siempre.
REPOSO_AMP_X_MAX, REPOSO_AMP_Y_MAX = 60, 40
REPOSO_ESCALA_MAX = 1.08
VELOCIDAD_MAX_PX_S, ESCALA_FRAME_MAX = 420, 0.04


def qa_movimiento_medido(plan_visual: dict, trazabilidad: list[dict]) -> dict:
    errores, metricas = [], {}
    for esc in (plan_visual or {}).get("escenas", []):
        idx = esc["escena"]
        sel = {m["id"] for m in esc.get("movimientos", [])}
        frames = [f for f in trazabilidad if f.get("escena") == idx]
        if not frames:
            continue
        t0 = min(f.get("t", 0) for f in frames)
        por_nombre: dict[str, list] = {}
        for f in frames:
            for per in f.get("personajes", []):
                por_nombre.setdefault(per["nombre"], []).append(
                    (f.get("t", 0), per["caja"]))
        met = {}
        for nombre, serie in por_nombre.items():
            serie.sort()
            vel_max = esc_frame_max = 0.0
            for (ta, ca), (tb, cb) in zip(serie, serie[1:]):
                if ta - t0 < 1.2:
                    continue  # ventana de entrada M1/M6, no reposo
                dt = max(1e-6, tb - ta)
                vel_max = max(vel_max, abs(cb["x"] - ca["x"]) / dt,
                              abs(cb["y"] - ca["y"]) / dt)
                if ca["alto"]:
                    esc_frame_max = max(esc_frame_max,
                                        abs(cb["alto"] / ca["alto"] - 1))
            reposo = [c for t, c in serie if t - t0 >= 1.2]
            amp_x = (max(c["x"] for c in reposo)
                     - min(c["x"] for c in reposo)) if reposo else 0
            amp_y = (max(c["y"] for c in reposo)
                     - min(c["y"] for c in reposo)) if reposo else 0
            escala = (max(c["alto"] for c in reposo)
                      / max(1, min(c["alto"] for c in reposo))) if reposo else 1.0
            met[nombre] = {"amplitud_reposo_x_px": round(amp_x, 1),
                           "amplitud_reposo_y_px": round(amp_y, 1),
                           "escala_reposo_ratio": round(escala, 4),
                           "velocidad_max_px_s": round(vel_max, 1),
                           "escala_por_frame_max": round(esc_frame_max, 4)}
            if vel_max > VELOCIDAD_MAX_PX_S:
                errores.append(f"escena {idx} {nombre}: velocidad "
                               f"{vel_max:.0f}px/s > {VELOCIDAD_MAX_PX_S}")
            if esc_frame_max > ESCALA_FRAME_MAX:
                errores.append(f"escena {idx} {nombre}: salto de escala "
                               f"{esc_frame_max:.1%} por frame")
            if not (sel & {"M4", "M6", "M12"}):
                if amp_x > REPOSO_AMP_X_MAX or amp_y > REPOSO_AMP_Y_MAX:
                    errores.append(
                        f"escena {idx} {nombre}: deriva en reposo "
                        f"x={amp_x:.0f}px y={amp_y:.0f}px sin justificacion")
                if escala > REPOSO_ESCALA_MAX:
                    errores.append(
                        f"escena {idx} {nombre}: respiracion de escala "
                        f"en reposo x{escala:.3f} sin justificacion")
        metricas[idx] = met
    return {"ok": not errores, "errores": sorted(set(errores)),
            "metricas": metricas}


def qa_ejecucion(plan_visual: dict, trazabilidad: list[dict],
                 ancho: int = 1080, alto: int = 1920) -> dict:
    """QA: lo seleccionado se ejecuto (trace), rostros dentro de lienzo,
    sin encime grave entre personajes. Bloquea si no."""
    errores, por_escena = [], {}
    for esc in (plan_visual or {}).get("escenas", []):
        idx = esc["escena"]
        sel = {m["id"] for m in esc.get("movimientos", [])}
        frames = [f for f in trazabilidad if f.get("escena") == idx]
        ejecutados = set()
        for f in frames:
            ejecutados |= set(f.get("movimientos", {}).get("ids", []))
        faltan = sel - ejecutados
        if faltan:
            errores.append(f"escena {idx}: movimientos no ejecutados {sorted(faltan)}")
        for f in frames:
            cajas = [p["caja"] for p in f.get("personajes", [])]
            for c in cajas:
                if c["x"] < -40 or c["x"] + c["ancho"] > ancho + 40 or c["y"] < 0:
                    errores.append(f"escena {idx} t={f.get('t')}: personaje "
                                   "fuera de lienzo/rostro cortado")
                    break
            for i in range(len(cajas)):
                for j in range(i + 1, len(cajas)):
                    a, b = cajas[i], cajas[j]
                    ox = max(0, min(a["x"] + a["ancho"], b["x"] + b["ancho"])
                             - max(a["x"], b["x"]))
                    oy = max(0, min(a["y"] + a["alto"], b["y"] + b["alto"])
                             - max(a["y"], b["y"]))
                    menor = min(a["ancho"] * a["alto"], b["ancho"] * b["alto"])
                    if menor and ox * oy / menor > 0.35:
                        errores.append(f"escena {idx} t={f.get('t')}: encime "
                                       f"personajes {ox * oy / menor:.0%}")
                        break
        por_escena[idx] = {"seleccionados": sorted(sel),
                           "ejecutados": sorted(ejecutados & sel),
                           "frames": len(frames)}
    medido = qa_movimiento_medido(plan_visual, trazabilidad)
    errores += medido["errores"]
    # errores repetidos por frame: resumir unicos
    errores = sorted(set(errores))
    return {"ok": not errores, "errores": errores[:20],
            "por_escena": por_escena,
            "movimiento_medido": medido["metricas"]}
