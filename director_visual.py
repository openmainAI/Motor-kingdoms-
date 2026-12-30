#!/usr/bin/env python3
"""Director visual Kingdoms: plan por acontecimiento, separado del motor.

Lee el guion y propone composicion por escena: obligatorios (nombrados,
salen de las llamadas LLAMA), complementarios (contexto con funcion:
heraldica de bandos, arquitectura por profundidad, objeto primer plano)
y decorativos. Evolucion del protagonista: encuadre/escala segun gana o
pierde poder en la voz. Salida plan-visual.json que render ejecuta.
Complementarios solo se ejecutan si el recurso esta en inventario con
identidad exacta/licencia o marca Flow/HF declarado; si no, quedan como
propuesta para visto de Muse/Alejandro, no se inventa asset.
"""
from __future__ import annotations
import json, pathlib
import motor as motor_v6
import timestamps_palabra as tp
import oleo_estricto

PIERDE = ["entrega", "llora", "exilio", "muere", "cercada", "hambrienta",
          "sin salida", "derrota", "pierde", "encierran", "prision"]
GANA = ["hereda", "avanzan", "conquista", "vence", "manda", "corona",
        "gana", "entra", "reina"]
GUERRA = ["avanzan", "castillo", "batalla", "guerra", "cercada", "muros",
          "ejercito", "asedio"]
ENTREGA = ["entrega", "llaves", "rinde", "rendicion"]


def plan(guion: str, inventory: dict) -> dict:
    bloques = motor_v6.parse_bloques(guion)
    en_inventario = {tp.norm(r.get("nombre", "")) for r in inventory.get("resources", {}).values()
                     if not oleo_estricto.validar_recurso(r.get("nombre", ""), r)}
    escenas, escala_prota = [], 1.0
    for idx, bloque in enumerate(bloques):
        voz = tp.norm(bloque["voz"])
        obligatorios = [{"entidad": c["nombre"], "tipo": c["tipo"],
                         "funcion": "nombrado en la voz, entrada sincronizada"}
                        for c in bloque["llamadas"] if c["tipo"] in motor_v6.ASSET_TYPES]
        complementarios = []
        if any(p in voz for p in GUERRA):
            complementarios.append({
                "tipo": "heraldica", "funcion": "bandos en laterales, teatro de heraldica",
                "recurso_sugerido": "Escudo",
                "estado": "en_inventario" if "escudo" in en_inventario else "propuesto_sin_asset"})
            complementarios.append({
                "tipo": "arquitectura_profundidad",
                "funcion": "castillo fondo, lugar capa media, protagonista delante, parallax",
                "recurso_sugerido": None, "estado": "ejecutable_con_lugares_del_guion"})
        if any(p in voz for p in ENTREGA):
            complementarios.append({
                "tipo": "objeto_primer_plano",
                "funcion": "objeto de la entrega en primer plano con enfasis",
                "recurso_sugerido": "Escudo",
                "estado": "en_inventario" if "escudo" in en_inventario else "propuesto_sin_asset"})
        if any(p in voz for p in PIERDE):
            escala_prota = max(0.82, escala_prota - 0.06)
            evolucion = "pierde poder: protagonista se reduce y se aleja"
        elif any(p in voz for p in GANA):
            escala_prota = min(1.05, escala_prota + 0.03)
            evolucion = "gana poder: protagonista crece y manda el encuadre"
        else:
            evolucion = "mantiene presencia"
        for comp in complementarios:
            if comp["estado"] != "en_inventario":
                comp["prompt_flow_oleo"] = oleo_estricto.prompt_flow_oleo(
                    comp.get("recurso_sugerido") or comp["tipo"],
                    "heraldica y arquitectura de la escena, elemento grande "
                    "detras del protagonista ocupando mas de 3/4 de pantalla")
                comp["regla"] = ("complementario solo oleo/epoca/Flow declarado; "
                                 "sin exacto, generar en Flow y declarar")
        escenas.append({
            "escena": idx, "inicio": bloque["inicio"], "voz": bloque["voz"],
            "obligatorios": obligatorios, "complementarios": complementarios,
            "decorativos": [{"tipo": "vineta_y_sombra_papel",
                             "funcion": "profundidad sin distraer"}],
            "evolucion_protagonista": {"escala": round(escala_prota, 3),
                                       "descripcion": evolucion},
            "cierre_payoff": idx == len(bloques) - 1})
    return {"version": "1.0.0", "escenas": escenas,
            "regla": "oleo estricto: complementarios solo oleo_museo/pintura_historica/representacion_epoca/flow_declarado/hf_declarado; sin exacto, prompt Flow oleo listo"}


def guardar(base: pathlib.Path, guion: str, inventory: dict) -> dict:
    p = plan(guion, inventory)
    (base / "plan-visual.json").write_text(
        json.dumps(p, indent=2, ensure_ascii=False), encoding="utf-8")
    return p
