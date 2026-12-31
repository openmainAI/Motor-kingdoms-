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
import movimientos

PIERDE = ["entrega", "llora", "exilio", "muere", "cercada", "hambrienta",
          "sin salida", "derrota", "pierde", "encierran", "prision"]
GANA = ["hereda", "avanzan", "conquista", "vence", "manda", "corona",
        "gana", "entra", "reina"]
GUERRA = ["avanzan", "castillo", "batalla", "guerra", "cercada", "muros",
          "ejercito", "asedio"]
ENTREGA = ["entrega", "llaves", "rinde", "rendicion"]

# Entidades/objetos narrados que exigen LLAMA en su escena: si la voz
# los nombra y no entran, el disparador se pierde (Zagal, Ronda,
# Malaga, Batallador, tributo, lodo... en Boabdil/Urraca).
LEXICO_SIN_LLAMA = {
    "zagal": "personaje", "batallador": "personaje",
    "candespina": "lugar", "viadangos": "lugar",
    "ronda": "lugar", "malaga": "lugar", "lucena": "lugar",
    "castilla": "lugar", "galicia": "lugar", "leon": "lugar",
    "granada": "lugar", "alhambra": "lugar", "santiago": "lugar",
    "aixa": "personaje", "gelmirez": "personaje",
    "tributo": "objeto", "caballo": "objeto", "lodo": "objeto",
    "llaves": "objeto", "espada": "objeto", "escudo": "objeto",
    "corona": "objeto", "trono": "objeto", "bandera": "objeto",
    "castillo": "lugar", "batalla": "objeto",
}
_VARIANTES_SIN_LLAMA = {
    "caballos": "caballo", "caballeria": "caballo", "llave": "llaves",
    "espadas": "espada", "escudos": "escudo", "banderas": "bandera",
    "castillos": "castillo", "batallas": "batalla", "coronas": "corona",
    "tronos": "trono", "tributos": "tributo",
}
# LLAMA que cubre el alias narrado (Alfonso cubre Batallador).
_ALIAS_CUBRE = {"batallador": {"alfonso"}, "zagal": {"zagal"},
                "leon": {"leon"}}


def entidades_sin_llama(guion: str) -> list[dict]:
    """Entidades/objetos nombrados en la voz sin LLAMA en esa escena."""
    import re
    salida = []
    for idx, bloque in enumerate(motor_v6.parse_bloques(guion)):
        voz = tp.norm(bloque["voz"])
        llamadas = {tp.norm(c["nombre"]) for c in bloque["llamadas"]}
        tokens_llama = {t for n in llamadas for t in n.split()}
        detectadas = {}
        for palabra in re.findall(r"[a-z]+", voz):
            canonica = _VARIANTES_SIN_LLAMA.get(palabra, palabra)
            if canonica in LEXICO_SIN_LLAMA:
                detectadas[canonica] = LEXICO_SIN_LLAMA[canonica]
        for entidad, tipo in detectadas.items():
            cubre = _ALIAS_CUBRE.get(entidad, {entidad})
            if entidad in tokens_llama or cubre & tokens_llama:
                continue
            salida.append({"entidad": entidad, "tipo": tipo,
                           "escena": idx, "voz": bloque["voz"],
                           "error": f"escena {idx}: '{entidad}' narrado "
                                    "sin LLAMA, disparador perdido"})
    return salida


def plan(guion: str, inventory: dict) -> dict:
    bloques = motor_v6.parse_bloques(guion)
    sin_llama = entidades_sin_llama(guion)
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
        sem = analizar_beat(bloque["voz"], bloque["llamadas"])
        escenas.append({
            "escena": idx, "inicio": bloque["inicio"], "voz": bloque["voz"],
            "semantica": sem,
            "direccion": {"encuadre": sem["encuadre"], "foco": sem["foco"],
                          "camara": sem["camara"],
                          "cartografia": sem["cartografia"],
                          "entrada_salida": "entra al nombrarlo, permanece "
                          "mientras la narracion lo sostiene, sale al cambiar "
                          "el acontecimiento"},
            "recursos": recursos_para_beat(sem, inventory),
            "obligatorios": obligatorios, "complementarios": complementarios,
            "entidades_sin_llama": [s for s in sin_llama
                                    if s["escena"] == idx],
            "decorativos": [{"tipo": "vineta_y_sombra_papel",
                             "funcion": "profundidad sin distraer"}],
            "evolucion_protagonista": {"escala": round(escala_prota, 3),
                                       "descripcion": evolucion},
            "movimientos": movimientos.seleccionar(
                idx, len(bloques), bloque["voz"], bloque["llamadas"], sem),
            "cierre_payoff": idx == len(bloques) - 1})
    errores = [s["error"] for s in sin_llama]
    for esc in escenas:
        errores += [f"escena {esc['escena']}: {e}" for e in
                    movimientos.validar_seleccion(esc["movimientos"])]
    return {"version": "2.0.0-semantico", "escenas": escenas,
            "entidades_sin_llama": sin_llama,
            "errores": errores, "bloqueos": list(errores),
            "regla": "oleo estricto: complementarios solo oleo_museo/pintura_historica/representacion_epoca/flow_declarado/hf_declarado; sin exacto, prompt Flow oleo listo"}


def guardar(base: pathlib.Path, guion: str, inventory: dict) -> dict:
    p = plan(guion, inventory)
    (base / "plan-visual.json").write_text(
        json.dumps(p, indent=2, ensure_ascii=False), encoding="utf-8")
    return p

# --- Director semantico (orden 30 dic 2026): comprende el guion ---
# Lexico de acontecimientos/entidades/acciones. Cada beat decide que
# mostrar y por que; el encuadre sale del significado, no de plantilla.
LEXICO = {
 "objeto": ["trono","corona","llaves","llave","espada","escudo","bandera",
   "estandarte","pergamino","cetro","anillo","sello","moneda","cruz"],
 "animal": ["caballo","caballos","caballeria","jinete","jinetes","halcon"],
 "arquitectura": ["castillo","fortaleza","alcazar","palacio","muralla","murallas",
   "torre","torres","catedral","mezquita","puente","puerta"],
 "ciudad": ["ciudad","capital","pueblo","villa","puerto"],
 "territorio": ["reino","reinos","territorio","frontera","fronteras","imperio",
   "provincia","tierras","dominio","corona de"],
 "pueblo": ["pueblo","gente","campesinos","soldados","tercios","ejercito","tropas","multitud"],
}
ACCIONES = {
 "entrega": ["entrega","entregar","entrego","entregara","entregase","rinde","rendicion","cede","cedio","devuelve","devolvio"],
 "batalla": ["batalla","guerra","asedio","cercada","ataca","defiende","carga","choque"],
 "coronacion": ["corona","coronado","hereda","proclama","reina","rey de"],
 "expansion": ["conquista","conquistan","expande","anexa","gana territorio","avanzan"],
 "perdida": ["pierde","perdida","cae","exilio","expulsa","se parte","se separa"],
 "muerte": ["muere","muerte","asesina","ejecuta"],
 "encierro": ["encierran","prision","encerrada","cautiva"],
 "viaje": ["llega","parte","cruza","marcha","huye"],
}
CARTOGRAFIA_OK = {"expansion","perdida"}  # + territorio/frontera nombrado

def _contiene(voz, palabras):
    import re
    return [p for p in palabras
            if re.search(r"(?<![a-z])" + re.escape(p) + r"(?![a-z])", voz)]

NEGACION = ["se nego", "se niega", "no quiso", "no quiere", "nunca entrego",
            "no entrego", "no entrega", "rehuso", "rechazo entregar"]
EXIGENCIA = ["exigio", "exige", "demando", "demanda", "ordeno que",
             "pidio que", "reclamo que", "ultimatum"]
CAUSA = ["porque", "ya que", "debido a", "a causa de", "por eso"]
CONSECUENCIA = ["por eso", "entonces", "asi que", "en consecuencia",
                "de modo que", "por lo tanto"]

def analizar_narrativa(voz_raw: str, llamadas=None) -> dict:
    """Comprension determinista mejorada: negacion, exigencia,
    agente/paciente, causa y consecuencia. Distingue entregar vs
    negarse a entregar vs exigir la entrega: mismo lexico, distinto
    acontecimiento y distinta representacion visual."""
    voz = tp.norm(voz_raw)
    nombrados = [c["nombre"] for c in (llamadas or [])
                 if c["tipo"] in motor_v6.ASSET_TYPES]
    # agentes por posicion: nombres propios capitalizados en el texto
    import re
    propios = re.findall(r"\b[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+\b", voz_raw)
    personas = []
    for n in nombrados + propios:
        if tp.norm(n) not in [tp.norm(x) for x in personas]:
            personas.append(n)
    negada = bool(_contiene(voz, NEGACION)) or "se nego" in voz
    exigida = bool(_contiene(voz, EXIGENCIA))
    entrega = bool(_contiene(voz, ACCIONES["entrega"]))
    if negada and entrega:
        modalidad, agente = "negativa", (personas[0] if personas else None)
        paciente = personas[1] if len(personas) > 1 else None
    elif exigida:
        modalidad = "exigencia"
        agente = personas[0] if personas else None
        paciente = personas[1] if len(personas) > 1 else None
    elif entrega:
        modalidad, agente = "entrega_realizada", (personas[0] if personas else None)
        paciente = personas[1] if len(personas) > 1 else None
    else:
        modalidad, agente, paciente = "afirmada", (personas[0] if personas else None), None
    return {"modalidad": modalidad, "agente": agente, "paciente": paciente,
            "personas": personas, "negacion": negada, "exigencia": exigida,
            "causa": _contiene(voz, CAUSA), "consecuencia": _contiene(voz, CONSECUENCIA),
            "relacion": (f"{agente} -> {modalidad} -> {paciente or 'objeto/territorio'}"
                         if agente else modalidad)}

def analizar_beat(voz_raw: str, llamadas: list | None = None) -> dict:
    voz = tp.norm(voz_raw)
    narrativa = analizar_narrativa(voz_raw, llamadas)
    entidades = {tipo: _contiene(voz, pal) for tipo, pal in LEXICO.items()}
    entidades = {k: v for k, v in entidades.items() if v}
    acciones = [a for a, pal in ACCIONES.items() if _contiene(voz, pal)]
    nombrados = [{"entidad": c["nombre"], "tipo": c["tipo"]}
                 for c in (llamadas or []) if c["tipo"] in motor_v6.ASSET_TYPES]
    # Encuadre por significado: objeto de la accion = detalle; batalla/
    # territorio = general; emocion/muerte/encierro = primer plano;
    # coronacion/entrega con actores = medio; resto busto/medio.
    if narrativa["modalidad"] == "negativa":
        encuadre, foco = "primer_plano_tension", "rostro_que_se_niega_objeto_retenido"
        acciones = ["negativa_entrega"] + [a for a in acciones if a != "entrega"]
    elif narrativa["modalidad"] == "exigencia":
        encuadre, foco = "plano_medio_tension_dos_actores", "demandante_frente_a_paciente"
        acciones = ["exigencia"] + [a for a in acciones if a != "entrega"]
    elif "entrega" in acciones and entidades.get("objeto"):
        encuadre, foco = "detalle_objeto_con_actores", entidades["objeto"][0]
    elif "batalla" in acciones or "caballeria" in voz or "carga" in voz:
        encuadre, foco = "plano_general_accion", "accion"
    elif any(a in acciones for a in ("muerte","encierro")):
        encuadre, foco = "primer_plano", "rostro"
    elif entidades.get("objeto") and not nombrados:
        encuadre, foco = "detalle_objeto", entidades["objeto"][0]
    elif any(a in acciones for a in ("coronacion","expansion","perdida")):
        encuadre, foco = "plano_medio_monumental", "protagonista_y_lugar"
    else:
        encuadre, foco = "busto_o_medio", "protagonista"
    cartografia = bool(
        (set(acciones) & CARTOGRAFIA_OK and entidades.get("territorio"))
        or _contiene(voz, ["frontera","fronteras","territorio","se parte el reino",
                           "pierde el reino","conquista el reino","expansion"]))
    camara = {"detalle_objeto_con_actores":"punch_zoom_al_objeto_al_nombrarlo",
      "plano_general_accion":"travelling_lateral_parallax_capas",
      "primer_plano":"push_in_lento_sobre_rostro",
      "detalle_objeto":"punch_zoom_detalle",
      "plano_medio_monumental":"parallax_gloria_detras_protagonista",
      "primer_plano_tension":"push_in_rostro_objeto_retenido_sin_entregar",
      "plano_medio_tension_dos_actores":"parallax_dos_actores_enfrentados",
      "busto_o_medio":"push_in_lento_personaje_en_reposo_estable"}[encuadre]
    necesarios = []
    for n in nombrados:
        necesarios.append({**n, "por_que": "nombrado en la narracion"})
    for tipo, pals in entidades.items():
        for p in pals:
            if not any(tp.norm(n["entidad"]) == p for n in nombrados):
                necesarios.append({"entidad": p, "tipo": tipo,
                    "por_que": f"la narracion lo menciona ({tipo})"})
    return {"que_sucede": acciones or ["presentacion"], "narrativa": narrativa,
            "entidades": entidades,
            "nombrados": nombrados, "elementos_necesarios": necesarios,
            "encuadre": encuadre, "foco": foco, "camara": camara,
            "cartografia": {"usar": cartografia,
                "motivo": ("territorio/frontera/conquista/perdida narrado"
                           if cartografia else "sin acontecimiento territorial: no decorativo")},
            "cuerpo_completo": "solo si la accion lo exige, no impuesto"}

def recursos_para_beat(sem: dict, inventory: dict) -> list:
    en_inv = {tp.norm(r.get("nombre","")) for r in inventory.get("resources",{}).values()
              if not oleo_estricto.validar_recurso(r.get("nombre",""), r)}
    salida = []
    for e in sem["elementos_necesarios"]:
        nombre = e["entidad"]
        if tp.norm(nombre) in en_inv:
            salida.append({**e, "estado": "en_inventario_oleo"})
        else:
            salida.append({**e, "estado": "solicitar_flow_declarado",
                "prompt_flow_oleo": oleo_estricto.prompt_flow_oleo(
                    nombre, f"{e['tipo']} de la escena, oleo historico "
                    "cinematografico, textura pictorica, luz natural, "
                    "arquitectura/vestuario coherentes con la epoca, "
                    "composicion monumental documental, recorte limpio"),
                "regla": "primero pintura/oleo/representacion historica; "
                         "sin exacto o calidad insuficiente, Flow declarado con QA"})
    return salida

# Contrato Muse-modelo API-motor (diseno, SIN conexion ni gasto):
# Muse director creativo; modelo API cerebro auxiliar de interpretacion;
# motor ejecuta; QA independiente rechaza. Modelo no inventa historia
# ni ordena renders. Motor solo ejecuta decisiones aprobadas por Muse.
CONTRATO_MODELO_API = {
 "entrada": {"guion": "texto VOZ/LLAMA", "contexto_historico": "hechos verificados",
             "inventario": "recursos oleo disponibles", "reglas": "ESPECIFICACION-VISUAL"},
 "salida": {"acontecimientos": [{"que_sucede": "str", "quien": ["str"],
             "donde": "str", "relaciones": ["str"],
             "elementos_visuales": ["str"], "encuadre_sugerido": "str"}],
            "elementos_faltantes": ["str"], "dudas": ["str"]},
 "validacion": "esquema + entidades nombradas en guion + sin hechos nuevos",
 "decision_muse": ["acepta", "corrige", "rechaza"],
 "motor": "solo decisiones aprobadas por Muse",
 "prohibido_modelo": ["inventar historia", "ordenar renders",
                      "publicar", "gastar", "sustituir oleo por generico"],
}

def validar_desglose_modelo(desglose: dict, guion: str) -> dict:
    """Valida salida de un modelo auxiliar antes de que Muse decida.
    Rechaza hechos/entidades no presentes en el guion y ordenes."""
    errores = []
    if not isinstance(desglose, dict) or "acontecimientos" not in desglose:
        return {"ok": False, "errores": ["sin acontecimientos"],
                "decision_muse": "rechaza"}
    voz = tp.norm(guion)
    for a in desglose.get("acontecimientos", []):
        for campo in ("que_sucede", "quien", "donde", "elementos_visuales"):
            if campo not in a:
                errores.append(f"acontecimiento sin {campo}")
        for quien in a.get("quien", []):
            if tp.norm(quien) not in voz:
                errores.append(f"personaje inventado no narrado: {quien}")
        if a.get("orden_render") or a.get("publicar"):
            errores.append("modelo no ordena renders ni publica")
    return {"ok": not errores, "errores": errores,
            "decision_muse": "acepta_o_corrige" if not errores else "rechaza"}


EVALUACION_MODELO_API = {
 "cuando_si": "guiones con negaciones, causas o relaciones que el "
              "lexico determinista no resuelva, tras medir errores reales",
 "costo_estimado": "sin conectar: 0. Si se conecta, 1 llamada por guion "
                   "(~2-5k tokens entrada, ~1k salida JSON) por pieza; "
                   "precio exacto depende del proveedor y requiere si "
                   "explicito de Alejandro, cero pesos sin su si",
 "riesgos": ["inventar hechos historicos", "costo por pieza",
             "dependencia de proveedor", "latencia", "salida no valida"],
 "mitigacion": "validador de esquema/entidades, Muse acepta/corrige/"
               "rechaza, QA independiente bloquea, fallback determinista",
 "decision": "no conectar todavia: primero cerrar render por encuadre "
             "y medir errores de comprension en producciones reales",
}
