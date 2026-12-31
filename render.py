#!/usr/bin/env python3
"""Render integrado Kingdoms: guion + inventario + voz = mp4 1080x1920 30fps.

Uso: render.py produccion/ --voz voz.mp3 --salida reel.mp4
Lee guion.guion e inventory.json de la carpeta, corre motor v6 (gate
inventario completo), QA visual puerta dura y renderiza PIL/ffmpeg por
capas: fondo oleo oscurecido, centro desplaza, rival derecha,
castillo-gloria, titulo serif marfil, spring/parallax/punch-zoom.
Fallback sin pintura exacta: origen flow_declarado/hf_declarado en
inventario, aceptado solo con esa marca y QA visual >= 8/10 (nota >= 80
en su recorte; escena completa >= 85). IA nunca disfrazada de museo.
"""
from __future__ import annotations
import argparse, json, math, os, pathlib, subprocess, sys
from PIL import Image, ImageDraw, ImageFilter, ImageEnhance, ImageFont

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import motor as motor_v6
import qa_visual
import urraca
import timestamps_palabra
import sincronizador
import director_visual
import qa_postrender
import qa_tecnico
import oleo_estricto
import repeticion
import movimientos

W, H, FPS = 1080, 1920, 30
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"
ORIGENES_GENERADOS = {"flow_declarado", "hf_declarado"}


GLORIA_ANCHO = 1280  # 94% de 1080, >76% (821px) gloria monumental v08
GLORIA_MIN_PX = 821


def _errores_variantes(inventory: dict) -> list[str]:
    """Variante silenciosa prohibida: personaje en >=3 escenas con un
    solo retrato base (mismo busto Boabdil/Urraca) bloquea el gate."""
    errores = []
    n_fondos = len(inventory.get("fondos_por_escena") or {})
    for clave, res in (inventory.get("resources") or {}).items():
        if res.get("tipo") != "personaje":
            continue
        escenas = res.get("escenas")
        n = len(escenas) if isinstance(escenas, list) else 0
        variantes = res.get("variantes_por_escena") or {}
        n = max(n, len(variantes))
        if res.get("rol") == "protagonista" or \
                inventory.get("protagonista") in (clave, res.get("nombre")):
            n = max(n, n_fondos)
        distintas = {v for v in variantes.values() if v}
        if n >= 3 and len(distintas) < 2:
            errores.append(
                f"{res.get('nombre', clave)}: protagonista/personaje en "
                f"{n} escenas sin variantes (mismo retrato base); "
                "variantes_por_escena con >=2 obras distintas o no hay render")
    return errores


def _errores_gloria_gate(inventory: dict, base=None) -> list[str]:
    """Gloria solo silueta alpha PNG: jpg/rectangulo no entra con
    mascara ovalada inventada en render."""
    errores = []
    for clave, res in (inventory.get("resources") or {}).items():
        if res.get("tipo") != "lugar":
            continue
        asset = str(res.get("asset") or "")
        if not asset.lower().endswith(".png"):
            errores.append(
                f"{res.get('nombre', clave)}: gloria sin silueta alpha "
                f"PNG ({asset or 'sin asset'}); mascara ovalada prohibida, "
                "recorte PNG limpio o hueco Flow declarado")
            continue
        if base is not None:
            ruta = pathlib.Path(base) / asset
            if ruta.is_file():
                try:
                    with Image.open(ruta) as im:
                        alfa = im.convert("RGBA").getchannel("A")
                        if alfa.getextrema()[0] > 245:
                            errores.append(
                                f"{res.get('nombre', clave)}: gloria PNG "
                                "opaco rectangular sin silueta alpha")
                except Exception as error:
                    errores.append(f"{res.get('nombre', clave)}: gloria "
                                   f"no medible: {error}")
    return errores


def gate_inventario(inventory: dict, base=None) -> list[str]:
    """Puerta oleo estricto con visual_contract: bloquea mp4 antes de
    ffmpeg si algun elemento no es oleo/epoca/Flow declarado con
    procedencia, style_score>=9, revision Muse y SHA aprobado."""
    errores = oleo_estricto.validar_inventario(
        inventory, base=base, exigir_contrato=True)
    # Fondo retrato/personajes: validar_fondo explicito + fondo que es
    # el asset/original de un personaje aunque declare Flow.
    assets_personaje = {}
    for res in (inventory.get("resources") or {}).values():
        if res.get("tipo") == "personaje":
            for campo in ("asset", "original"):
                if res.get(campo):
                    assets_personaje[str(res[campo])] = res.get("nombre")
    for esc, fondo in (inventory.get("fondos_por_escena") or {}).items():
        if isinstance(fondo, dict):
            errores += oleo_estricto.validar_fondo(f"fondo escena {esc}", fondo)
            if str(fondo.get("path") or "") in assets_personaje:
                errores.append(
                    f"fondo escena {esc}: fondo es el retrato de "
                    f"{assets_personaje[str(fondo.get('path'))]}, "
                    "escenario vacio Flow obligatorio")
    errores += _errores_variantes(inventory)
    errores += _errores_gloria_gate(inventory, base)
    # Escudo tarjeta gigante: alto>480 solo detalle declarado.
    for clave, res in (inventory.get("resources") or {}).items():
        cfg = res.get("objeto_render") or {}
        if "escudo" in str(res.get("nombre", clave)).lower() \
                and isinstance(cfg.get("alto"), (int, float)) \
                and cfg["alto"] > 480 and not cfg.get("detalle"):
            errores.append(
                f"{res.get('nombre', clave)}: escudo alto {cfg['alto']}px "
                ">480 sin detalle declarado (escudo tarjeta)")
    errores += [f"repeticion: {e}"
                for e in repeticion.errores_repeticion(inventory, base=base)]
    return list(dict.fromkeys(errores))


def variante_para_escena(recurso: dict, escena_idx: int) -> str:
    """Variante del protagonista por acontecimiento/escena, no un
    unico asset estatico por nombre."""
    variantes = recurso.get("variantes_por_escena") or {}
    return variantes.get(str(escena_idx), recurso["asset"])


def caja_rostro(caja: dict, clase: str | None = None) -> dict:
    """Zona facial inteligente por clase (parche guardian GPT):
    busto o sin clase: franja 40% alto, 55% ancho centrado;
    cuerpo_completo: cabeza 12% borde superior; medio_cuerpo 25%."""
    clase = clase or caja.get("clase") or "busto"
    frac = {"cuerpo_completo": 0.12, "medio_cuerpo": 0.25}.get(clase, 0.40)
    return {"x": caja["x"] + caja["ancho"] * 0.225, "y": caja["y"],
            "ancho": caja["ancho"] * 0.55, "alto": caja["alto"] * frac}


def _intersecta(a: dict, b: dict) -> bool:
    return not (a["x"] + a["ancho"] <= b["x"] or b["x"] + b["ancho"] <= a["x"]
                or a["y"] + a["alto"] <= b["y"] or b["y"] + b["alto"] <= a["y"])


def recolocar_objeto_fuera_rostro(caja_obj: dict, cajas_personaje: list,
                                  margen: int = 12):
    """Si el objeto invade ojos/nariz/boca, busca en rejilla lateral
    Y vertical (bajar el objeto bajo el rostro es valido: tabardo/
    espada en primer plano bajo) la posicion mas cercana que no
    intersecte ninguna caja facial con margen y quepa en lienzo.
    Devuelve (caja, recolocado, sigue_invadiendo). v08 solo probaba
    desplazamientos laterales y dibujaba invadiendo igual."""
    caja = dict(caja_obj)
    rostros = [{"x": r["x"] - margen, "y": r["y"] - margen,
                "ancho": r["ancho"] + 2 * margen,
                "alto": r["alto"] + 2 * margen}
               for r in (caja_rostro(c) for c in cajas_personaje)]
    if not any(_intersecta(caja, r) for r in rostros):
        return caja, False, False
    candidatos = []
    for dy in range(0, 901, 40):
        for dx in range(-760, 761, 40):
            if abs(dy) + abs(dx) > 900:
                continue
            if dx == 0 and dy == 0:
                continue
            candidata = dict(caja, x=caja["x"] + dx, y=caja["y"] + dy)
            if candidata["x"] < 0 or candidata["x"] + candidata["ancho"] > W:
                continue
            if candidata["y"] < 0 or candidata["y"] + candidata["alto"] > H:
                continue
            if not any(_intersecta(candidata, r) for r in rostros):
                # preferir bajar poco y moverse lateral poco; bajar
                # bajo el rostro cuesta menos que cruzar la pantalla
                candidatos.append((abs(dy) * 1.0 + abs(dx) * 1.6, candidata))
    if candidatos:
        candidatos.sort(key=lambda c: c[0])
        return candidatos[0][1], True, False
    return caja, False, True


ESCUDO_ALTO_MAX = 480


def alto_objeto(nombre: str, cfg: dict) -> int:
    """Tamano segun tipo de objeto y llamada narrativa, no fijo.

    Escudo por defecto <=480 (antes 760: escudo tarjeta que dominaba
    la escena). Un alto explicito en cfg es configuracion del director
    y el gate lo rechaza si >480 sin detalle declarado; el render
    ademas lo clampea salvo encuadre detalle (alto_objeto_render)."""
    if cfg.get("alto"):
        return int(cfg["alto"])
    n = nombre.lower()
    if "estandarte" in n or "bandera" in n:
        return 840
    if "escudo" in n:
        return ESCUDO_ALTO_MAX
    if "espada" in n:
        return 680
    if "corona" in n:
        return 520
    return 640


def alto_objeto_render(nombre: str, cfg: dict, encuadre: str = "") -> int:
    """Alto efectivo en frame: escudo <=480 salvo detalle."""
    alto = alto_objeto(nombre, cfg)
    detalle = bool(cfg.get("detalle")) or encuadre.startswith("detalle_objeto")
    if "escudo" in nombre.lower() and not detalle:
        return min(alto, ESCUDO_ALTO_MAX)
    return alto


def interpolar_keyframes(keyframes, t):
    """Interpola x/y/escala/opacidad entre keyframes del motor.

    Movimiento continuo sin saltos entre escenas: el estado en el fin de
    una escena es el inicio de la siguiente porque ambos salen de la
    misma lista de keyframes del actor.
    """
    if not keyframes:
        return None
    kfs = sorted(keyframes, key=lambda k: k["t"])
    if t <= kfs[0]["t"]:
        return dict(kfs[0])
    if t >= kfs[-1]["t"]:
        return dict(kfs[-1])
    for a, b in zip(kfs, kfs[1:]):
        if a["t"] <= t <= b["t"]:
            span = max(1e-6, b["t"] - a["t"])
            u = (t - a["t"]) / span
            easing = b.get("easing", "ease-out")
            if easing == "ease-in":
                u = u * u
            elif easing == "ease-in-out":
                u = u * u * (3 - 2 * u)
            else:
                u = 1 - (1 - u) ** 2
            return {k: (a[k] + (b[k] - a[k]) * u if isinstance(a.get(k), (int, float))
                        else b.get(k)) for k in ("t", "x", "y", "escala", "opacidad")}
    return dict(kfs[-1])


PRIMER_PLANO_ANCHO_MAX = 1000  # <=1080 con margen de cara 40px/lado
MARGEN_CARA_PX = 40

ENCUADRE_RENDER = {
 # encuadre plan -> escala protagonista, desplazamiento cx, crop superior
 "primer_plano": {"escala": 1.42, "dx": 0, "crop_top": 0.55,
                  "ancho_max_px": PRIMER_PLANO_ANCHO_MAX,
                  "margen_cara_px": MARGEN_CARA_PX},
 "primer_plano_tension": {"escala": 1.35, "dx": -90, "crop_top": 0.60,
                          "ancho_max_px": PRIMER_PLANO_ANCHO_MAX,
                          "margen_cara_px": MARGEN_CARA_PX},
 "detalle_objeto_con_actores": {"escala": 0.80, "dx": -210, "crop_top": 1.0},
 "detalle_objeto": {"escala": 0.62, "dx": -300, "crop_top": 1.0},
 "plano_general_accion": {"escala": 0.60, "dx": 0, "crop_top": 1.0},
 "plano_medio_monumental": {"escala": 1.0, "dx": 0, "crop_top": 1.0},
 "plano_medio_tension_dos_actores": {"escala": 0.88, "dx": -170, "crop_top": 1.0},
 "busto_o_medio": {"escala": 0.92, "dx": 0, "crop_top": 1.0},
 "cuerpo_completo": {"escala": 0.98, "dx": 0, "crop_top": 1.0},
}

def parametros_encuadre(plan_visual, escena_idx):
    esc = (plan_visual or {}).get("escenas", [])
    enc = "busto_o_medio"
    if escena_idx < len(esc):
        enc = esc[escena_idx].get("direccion", {}).get("encuadre", enc)
    return enc, ENCUADRE_RENDER.get(enc, ENCUADRE_RENDER["busto_o_medio"])


def clamp_primer_plano(ancho: int, alto: int, cx: float,
                       ancho_max: int = PRIMER_PLANO_ANCHO_MAX,
                       margen: int = MARGEN_CARA_PX):
    """Primer plano sin cara cortada: ancho<=1080 (1000 con margen) y
    caja dentro del lienzo con margen lateral. Devuelve (ancho,alto,cx)."""
    if ancho > ancho_max:
        alto = round(alto * ancho_max / ancho)
        ancho = ancho_max
    cx = min(max(cx, margen + ancho / 2), W - margen - ancho / 2)
    return ancho, alto, cx

class Render:
    def __init__(self, base: pathlib.Path, timeline: dict, inventory: dict,
                 sincronizacion: dict | None = None, plan_visual: dict | None = None):
        self.base, self.timeline = base, timeline
        self.plan_visual = plan_visual or {"escenas": []}
        self.entradas = {(a["escena"], a["entidad"]): a["entrada_visual"]
                         for a in (sincronizacion or {}).get("apariciones", [])
                         if a.get("entrada_visual") is not None}
        self.assets, self.originales = {}, {}
        self.variantes = {}
        for res in inventory["resources"].values():
            self.assets[res["nombre"]] = res["asset"]
            self.originales[res["nombre"]] = res.get("original") or res["asset"]
            if res.get("variantes_por_escena"):
                self.variantes[res["nombre"]] = {
                    str(k): v for k, v in res["variantes_por_escena"].items()}
        self.objeto_cfg = {r["nombre"]: r.get("objeto_render", {})
                           for r in inventory["resources"].values()}
        self.encuadres = {r["nombre"]: r.get("encuadres_por_escena", {})
                          for r in inventory["resources"].values()}
        self.fondos_por_escena = {
            str(k): v for k, v in inventory.get("fondos_por_escena", {}).items()}
        self.fondo_stats = {}
        self.gloria_ocupacion = {}
        self.gloria_bloqueos = []
        self.cache, self.resize_cache, self.fondo_cache = {}, {}, {}
        # Entradas SOLO del registro sincronizador (protagonista,
        # lugares y objetos mismo registro); nada de nombrar()
        # primera palabra.
        self.objeto_rostro = {}
        # trazabilidad frame a frame para QA temporal rostro y gloria
        # medida en pixeles; se escribe trazabilidad-frames.json
        self.trace = []
        self.recolocar_cache = {}

    def img(self, path):
        if path not in self.cache:
            self.cache[path] = Image.open(self.base / path).convert("RGBA")
        return self.cache[path]

    @staticmethod
    def cover(im, zoom=1.0, shift=0):
        s = max(W / im.width, H / im.height) * zoom
        r = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
        x = max(0, min(r.width - W, (r.width - W) // 2 + shift))
        y = max(0, min(r.height - H, (r.height - H) // 2))
        return r.crop((x, y, x + W, y + H))

    @staticmethod
    def grado_calido(im):
        """Integracion pictorica: misma luz calida en todas las capas,
        como una sola obra (personaje, gloria y objeto)."""
        a = im.getchannel("A")
        rgb = im.convert("RGB")
        rgb = ImageEnhance.Color(rgb).enhance(1.14)
        rgb = ImageEnhance.Contrast(rgb).enhance(1.08)
        rgb = Image.blend(rgb, Image.new("RGB", rgb.size, (255, 178, 96)), 0.07)
        return Image.merge("RGBA", (*rgb.split(), a))

    @staticmethod
    def grado_piedra(im):
        """Gloria ciudad/fortaleza como castillos Urraca: piedra definida,
        torres legibles, baja saturacion naranja, recupera detalle."""
        a = im.getchannel("A"); rgb = im.convert("RGB")
        rgb = ImageEnhance.Color(rgb).enhance(1.25)
        rgb = Image.blend(rgb, Image.new("RGB", rgb.size, (214, 150, 80)), 0.18)
        rgb = ImageEnhance.Contrast(rgb).enhance(1.14)
        rgb = ImageEnhance.Sharpness(rgb).enhance(1.9)
        rgb = ImageEnhance.Brightness(rgb).enhance(1.04)
        return Image.merge("RGBA", (*rgb.split(), a))

    @staticmethod
    def spring(p):
        p = min(1.0, max(0.0, p))
        return 1 - math.exp(-6 * p)  # entrada amortiguada, sin rebote

    @staticmethod
    def paste(canvas, im, x, y, opacity=1.0):
        if opacity < 1.0:
            im = im.copy()
            im.putalpha(im.getchannel("A").point(lambda v: int(v * opacity)))
        canvas.alpha_composite(im, (round(x), round(y)))

    def estado_actor(self, actor, t_abs):
        """Estado interpolado de keyframes del motor en t_abs."""
        return interpolar_keyframes(actor.get("keyframes") or [], t_abs)

    def personaje(self, canvas, actor, t_local, dur, inicio=0, escena_idx=0):
        nombre, zona, anim = actor["nombre"], actor["pos"]["zona"], actor["animacion"]
        ruta_var = self.variantes.get(nombre, {}).get(str(escena_idx),
                                                      self.assets[nombre])
        encuadre, enc_p = parametros_encuadre(self.plan_visual, escena_idx)
        es_prota = actor.get("rol") == "protagonista"
        clave_var = (nombre, ruta_var, encuadre if es_prota else "rival")
        if clave_var not in self.resize_cache:
            base = self.grado_calido(self.img(ruta_var))
            bbox = base.getchannel("A").getbbox()
            base = base.crop(bbox) if bbox else base
            zoom_enc = float(self.encuadres.get(nombre, {}).get(
                str(escena_idx), {}).get("zoom", 1.0))
            if es_prota and enc_p["crop_top"] < 1.0:
                # primer plano real: recorte superior rostro/hombros
                base = base.crop((0, 0, base.width,
                                  round(base.height * enc_p["crop_top"])))
            if zoom_enc > 1.0:  # encuadre distinto: acercamiento al rostro
                nw, nh = round(base.width / zoom_enc), round(base.height / zoom_enc)
                base = base.crop(((base.width - nw) // 2, 0,
                                  (base.width - nw) // 2 + nw, nh))
            self.resize_cache[clave_var] = base
        im = self.resize_cache[clave_var]
        if im.width / max(1, im.height) > 0.75:  # busto: recorte central, ocultar corte
            margen = int(im.width * 0.15)
            im = im.crop((margen, 0, im.width - margen, im.height))
        alto_base = actor["pos"]["alto"]  # coreografia teatro motor: 70/65/60/45%
        if es_prota and escena_idx < len(self.plan_visual["escenas"]):
            # el encuadre del plan MANDA la composicion del mp4
            alto_base = round(alto_base * enc_p["escala"]
                              * self.plan_visual["escenas"][escena_idx]
                              ["evolucion_protagonista"]["escala"])
        entrada_sync = self.entradas.get((escena_idx, nombre))
        # Protagonista tambien entra al nombrarlo; unica excepcion
        # hook frame 0 escena 0, presente desde t=0 base Urraca.
        if actor.get("rol") == "protagonista":
            offset = 0.0  # continuidad: protagonista nunca desaparece
        else:
            offset = max(0.0, (entrada_sync if entrada_sync is not None
                               else inicio) - inicio)
        if t_local < offset:
            return {"nombre": nombre, "caja": {"x": 0, "y": 0, "ancho": 1, "alto": 1}}
        entrada = self.spring((t_local - offset) / 0.65)
        mov = getattr(self, "mov_frame", {})
        punch = 1 + 0.05 * math.exp(-((t_local - offset - 0.35) ** 2) / 0.06)
        if "punch" in mov:  # M4 consumido, acotado para no cortar rostro
            punch *= 1 + (mov["punch"] - 1) * 0.35
        # Reposo estable: sin bob/deriva/oscilacion automatica.
        # Solo entrada amortiguada, punch/rehook seleccionados (M4/M12).
        rehook = mov.get("rehook", 1.0)
        alto = round(alto_base * (0.84 + 0.16 * entrada) * punch * rehook)
        alto = min(alto, 1400)  # composicion: cabeza bajo titulo, sin zoom roto
        clave = (nombre, ruta_var, round(alto / 8) * 8)
        if clave not in self.resize_cache:
            self.resize_cache[clave] = im.resize(
                (round(im.width * clave[2] / im.height), clave[2]), Image.LANCZOS)
        r = self.resize_cache[clave]
        cx = actor["pos"]["x"] + actor["pos"]["ancho"] / 2
        if es_prota:
            cx += enc_p["dx"]
        estado = self.estado_actor(actor, inicio + t_local)
        if estado:  # keyframes del motor mandan el desplazamiento continuo
            cx += estado["x"] - actor["pos"]["x"]
        if anim == "avanza":
            cx += round((1 - entrada) * 200)
        if anim in ("desplaza", "crece"):
            cx -= round((1 - entrada) * 120)
        cx += round(mov.get("parallax_px", {}).get("personaje", 0))  # M2
        opacity = actor.get("opacidad", 1.0)
        if actor.get("sale"):
            cx -= round(max(0, t_local - (dur - 1.4)) * 130)
            opacity = max(0.0, 1 - max(0, t_local - (dur - 1.2)) / 1.2)
        if es_prota and encuadre.startswith("primer_plano"):
            # zoom cara cortada prohibido: ancho y margen de cara
            ancho_c, alto_c, cx = clamp_primer_plano(
                r.width, r.height, cx,
                enc_p.get("ancho_max_px", PRIMER_PLANO_ANCHO_MAX),
                enc_p.get("margen_cara_px", MARGEN_CARA_PX))
            if (ancho_c, alto_c) != r.size:
                clave_c = ("clamp_pp", nombre, ruta_var, ancho_c, alto_c)
                if clave_c not in self.resize_cache:
                    self.resize_cache[clave_c] = r.resize(
                        (ancho_c, alto_c), Image.LANCZOS)
                r = self.resize_cache[clave_c]
        clase = self.cache.get(("clase", nombre, ruta_var))
        if clase is None:
            try:
                clase = urraca.clasificar_recorte(self.base / ruta_var)["clase"]
            except Exception:
                clase = "medio_cuerpo"
            self.cache[("clase", nombre, ruta_var)] = clase
        cx = min(max(cx, r.width / 2 - 30), W - r.width / 2 + 30)
        pies = 1980 if clase == "busto" else 1710  # reposo: pies fijos
        clave_s = ("sombra", nombre, ruta_var, r.size)
        if clave_s not in self.cache:
            sombra = Image.new("RGBA", r.size, (0, 0, 0, 0))
            sombra.putalpha(r.getchannel("A").point(lambda v: int(v * 0.45))
                            .filter(ImageFilter.GaussianBlur(14)))
            self.cache[clave_s] = sombra
        self.paste(canvas, self.cache[clave_s], cx - r.width / 2 + 16, pies - r.height + 18, opacity)
        self.paste(canvas, r, cx - r.width / 2, pies - r.height, opacity)
        return {"nombre": nombre, "clase": clase, "encuadre": encuadre,
                "caja": {"x": cx - r.width // 2, "y": pies - r.height,
                         "ancho": r.width, "alto": r.height, "clase": clase}}

    _gloria_bbox_cache = {}

    @classmethod
    def _gloria_medida(cls, nombre, r, cx, cy):
        """Ancho visible medido sobre pixeles alfa de la capa gloria
        ya redimensionada y posicionada, recortado al lienzo."""
        clave = (nombre, r.size)
        if clave not in cls._gloria_bbox_cache:
            alfa = r.getchannel("A").point(lambda v: 255 if v > 16 else 0)
            cls._gloria_bbox_cache[clave] = alfa.getbbox()
        bbox = cls._gloria_bbox_cache[clave]
        if not bbox:
            return {"nombre": nombre, "ancho_visible_px": 0, "caja_visible": None}
        x0 = max(0, round(cx - r.width / 2 + bbox[0]))
        x1 = min(W, round(cx - r.width / 2 + bbox[2]))
        m = {"ancho_visible_px": max(0, x1 - x0),
             "caja_visible": {"x": x0, "y": round(cy - r.height / 2 + bbox[1]),
                              "ancho": max(0, x1 - x0), "alto": bbox[3] - bbox[1]}}
        return {"nombre": nombre, "ancho_visible_px": m["ancho_visible_px"],
                "caja_visible": m["caja_visible"]}

    def gloria(self, canvas, actor, t_local, inicio=0, escena_idx=0):
        """Lugar en gloria TODO recortado: solo silueta alpha PNG.

        Sin PNG con silueta no hay gloria (mascara ovalada eliminada:
        era el ovalo fantasma de Boabdil); queda bloqueo registrado."""
        ruta = self.assets[actor["nombre"]]
        if not ruta.lower().endswith(".png"):
            bloqueo = (f"gloria {actor['nombre']}: asset no PNG "
                       f"({ruta}), sin mascara ovalada no hay gloria")
            if bloqueo not in self.gloria_bloqueos:
                self.gloria_bloqueos.append(bloqueo)
            return None
        if ("gloria", ruta) in self.cache:
            im = self.cache[("gloria", ruta)]
            ancho = GLORIA_ANCHO
            alto = min(round(im.height * ancho / im.width), 1500)
            ancho = round(im.width * alto / im.height)
            entrada_sync = self.entradas.get((escena_idx, actor["nombre"]))
            offset = 0.0 if escena_idx == 0 else max(
                0.0, (entrada_sync if entrada_sync is not None else inicio) - inicio)
            entrada = self.spring((t_local - offset) / 0.55) if t_local >= offset else 0
            if entrada == 0:
                return
            escala = 0.88 + 0.12 * entrada + 0.04 * math.exp(-((t_local-offset-0.4)**2)/0.08) + 0.02 * min(1.0, t_local / 4)
            clave_r = ("gloria_r", ruta, round(ancho * escala / 8) * 8)
            if clave_r not in self.cache:
                self.cache[clave_r] = im.resize((round(ancho * escala), round(alto * escala)), Image.LANCZOS)
            r = self.cache[clave_r]
            cx = 540 + round(getattr(self, 'mov_frame', {}).get('parallax_px', {}).get('gloria', 0))
            cy = 735
            clave_s = ("gloria_sombra", ruta, r.size)
            if clave_s not in self.cache:
                sombra = Image.new("RGBA", r.size, (0, 0, 0, 0))
                sombra.putalpha(r.getchannel("A").point(lambda v: int(v * 0.45)).filter(ImageFilter.GaussianBlur(14)))
                self.cache[clave_s] = sombra
            if "gloria_resplandor" not in self.cache:
                glow = Image.new("RGBA", (1080, 900), (0, 0, 0, 0))
                ImageDraw.Draw(glow).ellipse((40, 60, 1040, 840), fill=(255, 190, 120, 34))
                self.cache["gloria_resplandor"] = glow.filter(ImageFilter.GaussianBlur(90))
            self.paste(canvas, self.cache["gloria_resplandor"], 0, cy - 450, min(1, entrada))
            self.paste(canvas, self.cache[clave_s], cx - r.width / 2 + 14, cy - r.height / 2 + 16, min(1, entrada + 0.55))
            self.paste(canvas, r, cx - r.width / 2, cy - r.height / 2, min(1, entrada + 0.55))
            return self._gloria_medida(actor["nombre"], r, cx, cy)
        im = self.grado_piedra(self.img(ruta))
        if im.getchannel("A").getextrema()[0] > 245:
            bloqueo = (f"gloria {actor['nombre']}: PNG opaco rectangular "
                       "sin silueta alpha, no hay gloria")
            if bloqueo not in self.gloria_bloqueos:
                self.gloria_bloqueos.append(bloqueo)
            return None
        bbox = im.getchannel("A").getbbox()
        if bbox:
            im = im.crop(bbox)
        self.cache[("gloria", ruta)] = im
        ancho = GLORIA_ANCHO
        alto = min(round(im.height * ancho / im.width), 1500)
        ancho = round(im.width * alto / im.height)
        entrada_sync = self.entradas.get((escena_idx, actor["nombre"]))
        offset = 0.0 if escena_idx == 0 else max(
            0.0, (entrada_sync if entrada_sync is not None else inicio) - inicio)
        if t_local < offset:
            return
        entrada = self.spring((t_local - offset) / 0.7)
        escala = 0.88 + 0.12 * entrada + 0.04 * math.exp(-((t_local-offset-0.4)**2)/0.08) + 0.02 * min(1.0, t_local / 4)
        r = im.resize((round(ancho * escala), round(alto * escala)), Image.LANCZOS)
        cx = 540 + round(getattr(self, 'mov_frame', {}).get('parallax_px', {}).get('gloria', 0))
        cy = 735
        sombra = Image.new("RGBA", r.size, (0, 0, 0, 0))
        sombra.putalpha(r.getchannel("A").point(lambda v: int(v * 0.45))
                        .filter(ImageFilter.GaussianBlur(14)))
        self.paste(canvas, sombra, cx - r.width / 2 + 14, cy - r.height / 2 + 16, min(1, entrada + 0.55))
        self.paste(canvas, r, cx - r.width / 2, cy - r.height / 2, min(1, entrada + 0.55))
        return self._gloria_medida(actor["nombre"], r, cx, cy)

    def objeto(self, canvas, actor, t_local, dur, inicio=0, escena_idx=0,
               cajas_personaje=None):
        """Objeto (escudo/espada/estandarte): entrada sincronizada,
        primer plano lateral sin tapar caras, punch-zoom de enfasis y
        salida al final del bloque. Ninguna llamada LLAMA ignorada."""
        nombre = actor["nombre"]
        entrada_sync = self.entradas.get((escena_idx, nombre))
        offset = max(0.0, (entrada_sync if entrada_sync is not None else inicio) - inicio)
        if t_local < offset:
            return None
        im = self.grado_calido(self.img(self.assets[nombre]))
        bbox = im.getchannel("A").getbbox()
        if bbox:
            im = im.crop(bbox)
        entrada = self.spring((t_local - offset) / 0.6)
        punch = 1 + 0.09 * math.exp(-((t_local - offset - 0.8) ** 2) / 0.12)
        mov_o = getattr(self, "mov_frame", {})
        if "pulso_objeto" in mov_o:  # M5 consumido
            punch *= mov_o["pulso_objeto"]
        cfg = self.objeto_cfg.get(nombre, {})
        enc_obj, _ = parametros_encuadre(self.plan_visual, escena_idx)
        factor_detalle = 1.35 if enc_obj.startswith("detalle_objeto") else 1.0
        alto_base = round(alto_objeto_render(nombre, cfg, enc_obj) * factor_detalle * (0.82 + 0.18 * entrada) * punch)
        if "escudo" in nombre.lower() and factor_detalle == 1.0 \
                and not cfg.get("detalle"):
            alto_base = min(alto_base, ESCUDO_ALTO_MAX)
        cx0 = cfg.get("cx", 795 if actor["pos"]["zona"] != "izquierda" else 285)
        estado = self.estado_actor(actor, inicio + t_local)
        if estado and not cfg.get("cx"):  # cfg director manda posicion
            cx0 += max(-120, min(120, estado["x"] - actor["pos"]["x"]))
        cy0 = cfg.get("cy", 1040)  # objeto en reposo estable, sin flotacion
        # Garantia rostro libre en TODO frame: recolocar lateral/
        # vertical y, si aun invade, reducir el objeto hasta que
        # quepa fuera de toda caja facial. Nunca dibujar invadiendo
        # en silencio (defecto v08): si ni reducido cabe, se registra
        # invasion y QA temporal bloquea el mp4.
        r = caja_obj = None
        recolocado = invade = True
        for factor in (1.0, 0.92, 0.84, 0.76, 0.68, 0.60, 0.52, 0.44):
            alto = round(alto_base * factor)
            clave = ("objeto", nombre, round(alto / 8) * 8)
            if clave not in self.resize_cache:
                self.resize_cache[clave] = im.resize(
                    (round(im.width * clave[2] / im.height), clave[2]),
                    Image.LANCZOS)
            candidato_r = self.resize_cache[clave]
            caja_cand = {"x": cx0 - candidato_r.width // 2,
                         "y": cy0 - candidato_r.height // 2,
                         "ancho": candidato_r.width, "alto": candidato_r.height}
            clave_rec = (nombre, clave[2], caja_cand["x"], caja_cand["y"],
                         tuple((round(c["x"] / 20), round(c["y"] / 20),
                                round(c["ancho"] / 20), round(c["alto"] / 20))
                               for c in (cajas_personaje or [])))
            if clave_rec not in self.recolocar_cache:
                self.recolocar_cache[clave_rec] = recolocar_objeto_fuera_rostro(
                    caja_cand, cajas_personaje or [])
            caja_cand, rec_cand, invade_cand = self.recolocar_cache[clave_rec]
            # la caja cacheada puede venir de un frame vecino: revalidar
            # contra las cajas reales de ESTE frame antes de aceptar
            if not invade_cand and any(
                    _intersecta(caja_cand, caja_rostro(c))
                    for c in (cajas_personaje or [])):
                caja_cand, rec_cand, invade_cand = recolocar_objeto_fuera_rostro(
                    caja_cand, cajas_personaje or [])
            r, caja_obj = candidato_r, caja_cand
            recolocado = rec_cand or factor < 1.0
            invade = invade_cand
            if not invade:
                break
        cx = caja_obj["x"] + r.width // 2
        cy = caja_obj["y"] + r.height // 2
        previo = self.objeto_rostro.get(nombre, {})
        self.objeto_rostro[nombre] = {
            "recolocado": bool(previo.get("recolocado") or recolocado),
            "invade_rostro": bool(previo.get("invade_rostro") or invade),
            "frames_invadiendo": previo.get("frames_invadiendo", 0) + (1 if invade else 0)}
        opacity = min(1.0, entrada + 0.4)
        if t_local > dur - 0.7:  # salida suave
            opacity *= max(0.0, (dur - t_local) / 0.7)
        clave_s = ("objeto_sombra", nombre, r.size)
        if clave_s not in self.cache:
            sombra = Image.new("RGBA", r.size, (0, 0, 0, 0))
            sombra.putalpha(r.getchannel("A").point(lambda v: int(v * 0.5))
                            .filter(ImageFilter.GaussianBlur(16)))
            self.cache[clave_s] = sombra
        self.paste(canvas, self.cache[clave_s], cx - r.width / 2 + 15, cy - r.height / 2 + 18, opacity)
        self.paste(canvas, r, cx - r.width / 2, cy - r.height / 2, opacity)
        fase = ("entrada" if t_local - offset < 0.65 else
                "salida" if t_local > dur - 0.7 else "permanencia")
        return {"nombre": nombre, "fase": fase,
                "caja": {"x": cx - r.width // 2, "y": cy - r.height // 2,
                         "ancho": r.width, "alto": r.height}}

    def titulo(self, canvas, texto, t_local):
        size = 74 if len(texto) <= 14 else 58
        font = ImageFont.truetype(FONT, size)
        d = ImageDraw.Draw(canvas)
        tw = d.textbbox((0, 0), texto, font=font)[2]
        capa = Image.new("RGBA", (tw + 60, size + 50), (0, 0, 0, 0))
        dc = ImageDraw.Draw(capa)
        dc.text((32, 22), texto, font=font, fill=(0, 0, 0, 200))
        dc.text((30, 20), texto, font=font, fill=(245, 238, 220, 255))
        escala = 0.9 + 0.1 * self.spring(t_local / 0.45)
        capa = capa.resize((round(capa.width * escala), round(capa.height * escala)), Image.LANCZOS)
        x_tit = (W - capa.width) / 2
        self.paste(canvas, capa, x_tit, 78)
        return {"texto": texto, "caja": {"x": x_tit, "y": 78,
                                         "ancho": capa.width,
                                         "alto": capa.height}}

    def frame(self, t):
        escenas = self.timeline["escenas"]
        idx = max(i for i, e in enumerate(escenas) if t >= e["inicio"])
        e = escenas[idx]
        dur = e["fin"] - e["inicio"]
        t_local = t - e["inicio"]
        p = t_local / dur if dur else 0
        sel_mov = []
        if idx < len(self.plan_visual.get("escenas", [])):
            sel_mov = self.plan_visual["escenas"][idx].get("movimientos", [])
        mov = movimientos.parametros_frame(sel_mov, t_local, dur, idx)
        self.mov_frame = mov
        fondo_nombre = next((a["nombre"] for a in e["actores"] if a["tipo"] == "lugar"),
                            e["actores"][0]["nombre"])
        fondo_esc = self.fondos_por_escena.get(str(idx), {})
        fondo_ruta = fondo_esc.get("path") or self.originales[fondo_nombre]
        clave_f = (fondo_ruta, idx, round(p * 12))
        if clave_f not in self.fondo_cache:
            f = self.cover(self.img(fondo_ruta),
                           zoom=(fondo_esc.get("zoom", 1.02)
                                 + (mov.get("camara_zoom", 1.0) - 1.0)
                                 + (mov.get("whip_zoom", 1.0) - 1.0) * 0.5),
                           shift=fondo_esc.get("shift", 0)
                           + round(mov.get("parallax_px", {}).get("fondo", 0)))
            # fondo VIVIDO base Urraca: textura y detalle conservados,
            # sin blur, sin oscurecer, saturado, luz calida
            f = ImageEnhance.Brightness(f).enhance(1.0)
            f = ImageEnhance.Contrast(f).enhance(1.12)
            f = ImageEnhance.Color(f).enhance(1.35)
            f = ImageEnhance.Sharpness(f).enhance(1.15)
            mapa_ruta = fondo_esc.get("mapa_fundido")
            if mapa_ruta and p < 0.6:
                # cartografia condicional: territorio historico ->
                # protagonista -> cambio territorial -> acontecimiento.
                # Fundido suave mapa de epoca a pintura, territorio
                # resaltado calido, nunca mapa moderno decorativo.
                mapa = self.cover(self.img(mapa_ruta).convert("RGB"), zoom=1.25 + 0.1 * p,
                                  shift=round(-160 + 320 * p))
                mapa = ImageEnhance.Color(mapa).enhance(1.6)
                mapa = Image.blend(mapa, Image.new("RGB", mapa.size, (214, 150, 70)), 0.22)
                alfa = max(0.0, 1.0 - p / 0.6) * 0.88
                f = Image.blend(f.convert("RGB"), mapa, alfa).convert("RGBA")
            self.fondo_cache[clave_f] = f
            hsv = self.fondo_cache[clave_f].convert("HSV")
            px = list(hsv.resize((54, 96)).getdata())
            self.fondo_stats[idx] = {
                "saturacion_media": round(sum(v[1] for v in px) / len(px) / 255, 3),
                "brillo_medio": round(sum(v[2] for v in px) / len(px) / 255, 3),
                "fondo": fondo_ruta}
        canvas = self.fondo_cache[clave_f].convert("RGBA")
        if "vineta" not in self.fondo_cache:
            vig = Image.new("L", (W, H), 0)
            ImageDraw.Draw(vig).ellipse((-320, -420, W + 320, H + 420), fill=255)
            self.fondo_cache["vineta"] = Image.eval(vig.filter(ImageFilter.GaussianBlur(180)),
                                                    lambda v: 255 - v)
        canvas.paste(Image.new("RGBA", (W, H), (0, 0, 0, 45)), (0, 0), self.fondo_cache["vineta"])
        if "atmosfera" in mov:  # M9 luz/brasas sin tapar caras
            atm = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            da = ImageDraw.Draw(atm)
            lx = mov["atmosfera"]["luz_x"]
            da.polygon([(lx, 0), (lx + 420, 0), (lx + 120, H), (lx - 300, H)],
                       fill=(255, 190, 120, 26))
            for i in range(mov["atmosfera"]["particulas"]):
                bx = (i * 173 + round(t * (18 + i % 37))) % W
                by = H - ((i * 211 + round(t * (30 + i % 50))) % H)
                da.ellipse((bx, by, bx + 4, by + 4), fill=(255, 170, 90, 95))
            canvas.alpha_composite(atm.filter(ImageFilter.GaussianBlur(6)))
        gloria_frame = []
        for actor in e["actores"]:
            # lugar/objeto solo actuan en escenas donde fueron llamados
            # (keyframes en la escena); no persisten como pegatina
            if actor["tipo"] == "lugar" and actor.get("llamado_en_escena"):
                medida = self.gloria(canvas, actor, t_local, e["inicio"], idx)
                if medida:
                    gloria_frame.append(medida)
                    previa = self.gloria_ocupacion.get(idx, {})
                    if medida["ancho_visible_px"] >= previa.get("ancho_px", 0):
                        self.gloria_ocupacion[idx] = {
                            "lugar": actor["nombre"],
                            "ancho_px": medida["ancho_visible_px"],
                            "ocupacion_ancho_pct": round(
                                medida["ancho_visible_px"] / W * 100, 1),
                            "minimo_76pct_px": GLORIA_MIN_PX,
                            "metodo": "medido bbox alfa en frame, no declarado"}
        cajas_personaje, personajes_frame = [], []
        for actor in e["actores"]:
            if actor["tipo"] == "personaje":
                dibujado = self.personaje(canvas, actor, t_local, dur, e["inicio"], idx)
                if dibujado and dibujado["caja"]["ancho"] > 1:
                    cajas_personaje.append(dibujado["caja"])
                    personajes_frame.append({
                        "nombre": actor["nombre"], "caja": dibujado["caja"],
                        "rostro": caja_rostro(dibujado["caja"])})
        objetos_frame = []
        for actor in e["actores"]:
            if actor["tipo"] == "objeto" and actor.get("llamado_en_escena"):
                dibujado = self.objeto(canvas, actor, t_local, dur, e["inicio"], idx,
                                       cajas_personaje)
                if dibujado:
                    objetos_frame.append(dibujado)
        enc_frame, _ = parametros_encuadre(self.plan_visual, idx)
        self.trace.append({"t": round(t, 4), "escena": idx,
                           "encuadre_plan": enc_frame,
                           "composicion": {
                               "protagonista_alto_px": max(
                                   [p["caja"]["alto"] for p in personajes_frame],
                                   default=0),
                               "objeto_alto_px": max(
                                   [o["caja"]["alto"] for o in objetos_frame],
                                   default=0),
                               "gloria_ancho_px": max(
                                   [g["ancho_visible_px"] for g in gloria_frame],
                                   default=0)},
                           "personajes": personajes_frame,
                           "objetos": objetos_frame,
                           "gloria": gloria_frame,
                           "movimientos": mov,
                           "fondo": fondo_ruta, "titulo": None})
        tit = next((a["titulo"] for a in e["actores"] if a["tipo"] == "titulo"), None)
        if tit:
            self.trace[-1]["titulo"] = self.titulo(canvas, tit, t_local)
        return canvas.convert("RGB")


def renderizar(base: pathlib.Path, voz: pathlib.Path, salida: pathlib.Path,
               duracion: float) -> dict:
    inventory = json.loads((base / "inventory.json").read_text(encoding="utf-8"))
    errores = gate_inventario(inventory, base)
    if errores:
        return {"ok": False, "errores": errores}
    guion = (base / "guion.guion").read_text(encoding="utf-8")
    registro = motor_v6.cargar_registro(base / "inventory.json")
    timeline = motor_v6.motor(guion, registro, duracion, asset_root=base)
    if not timeline["ok"]:
        return {"ok": False, "errores": timeline["errores"]}
    (base / "timeline.json").write_text(json.dumps(timeline, indent=2, ensure_ascii=False),
                                        encoding="utf-8")
    # QA visual por escena con cajas del timeline
    notas = []
    for e in timeline["escenas"]:
        actores = [{"nombre": a["nombre"], "caja": a["pos"]}
                   for a in e["actores"] if a["tipo"] == "personaje"]
        if actores:
            notas.append(qa_visual.evaluar_escena(actores))
    puerta = urraca.puerta_qa([n["nota"] for n in notas])
    if puerta["veredicto"] != "ORO":
        return {"ok": False,
                "errores": [f"puerta QA90 no es ORO ({puerta['veredicto']}): "
                            "promedio >=90 y ninguna escena <85 o no hay mp4"],
                "qa": notas, "puerta_qa": puerta}
    # hook frame 0 + todo impecable y todo recortado
    e0 = timeline["escenas"][0]
    tit0 = next((a["titulo"] for a in e0["actores"] if a["tipo"] == "titulo"), None)
    prota0 = next((a for a in e0["actores"] if a["tipo"] == "personaje"), None)
    hook = urraca.hook_frame0(tit0, (prota0["pos"]["alto"] / H) if prota0 else 0,
                              prota0 is not None)
    if not hook["ok"]:
        return {"ok": False, "errores": hook["errores"], "hook_frame0": hook}
    rutas_gate = [(res["nombre"], res["asset"], res.get("tipo"))
                  for res in inventory["resources"].values()]
    for res in inventory["resources"].values():
        for esc, ruta_var in (res.get("variantes_por_escena") or {}).items():
            rutas_gate.append((f"{res['nombre']} variante escena {esc}",
                               ruta_var, res.get("tipo")))
    for nombre_gate, asset_gate, tipo_gate in rutas_gate:
        ruta = base / asset_gate
        if ruta.suffix.lower() == ".png":
            imp = urraca.recorte_impecable(ruta, tipo=tipo_gate)
            if tipo_gate == "personaje" and imp["impecable"]:
                ana = urraca.qa_rostro_manos_vestuario(ruta)
                if not ana["ok"]:
                    return {"ok": False, "errores": [
                        f"{nombre_gate}: QA rostro/manos/vestuario: "
                        + "; ".join(ana["errores"])], "anatomia": ana}
            if not imp["impecable"]:
                return {"ok": False, "errores": [f"{nombre_gate}: recorte no impecable, "
                        "cambiar obra o Flow/HF declarado: " + "; ".join(imp["errores"])]}
    sincronizacion = sincronizador.cargar_o_generar(base, guion, inventory, duracion, voz)
    if sincronizacion["errores"]:
        return {"ok": False, "errores": sincronizacion["errores"],
                "sincronizacion": sincronizacion}
    plan_visual = director_visual.guardar(base, guion, inventory)
    if plan_visual.get("bloqueos"):
        return {"ok": False,
                "errores": [f"director: {b}"
                            for b in plan_visual["bloqueos"]],
                "plan_visual": plan_visual}
    os.environ["TMPDIR"] = os.path.expanduser("~/workspace/tmp-render")
    pathlib.Path(os.environ["TMPDIR"]).mkdir(parents=True, exist_ok=True)
    r = Render(base, timeline, inventory, sincronizacion, plan_visual)
    total = round(duracion * FPS)
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", str(voz),
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "19", "-preset", "medium",
           "-c:a", "aac", "-b:a", "160k", "-shortest", str(salida)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, env=os.environ.copy())
    for n in range(total):
        proc.stdin.write(r.frame(n / FPS).tobytes())
    proc.stdin.close()
    proc.wait()
    if proc.returncode != 0 or not salida.exists():
        return {"ok": False, "errores": ["ffmpeg fallo en render"]}
    (base / "trazabilidad-frames.json").write_text(
        json.dumps(r.trace, ensure_ascii=False), encoding="utf-8")
    qa_post = qa_postrender.evaluar_mp4(
        salida, timeline, sincronizacion, inventory, base,
        nota_geometrica=[n["nota"] for n in notas], trazabilidad=r.trace)
    (base / "qa-postrender.json").write_text(
        json.dumps(qa_post, indent=2, ensure_ascii=False), encoding="utf-8")
    # Segunda puerta: QA tecnico sobre el MP4 codificado, sin duplicar QA visual.
    limites_escena = [float(e["fin"]) for e in timeline["escenas"][:-1]]
    informe_tecnico = qa_tecnico.evaluar_mp4(salida, scene_boundaries=limites_escena)
    (base / "qa-tecnico.json").write_text(
        json.dumps(informe_tecnico, indent=2, ensure_ascii=False), encoding="utf-8")
    qa_mov = movimientos.qa_ejecucion(plan_visual, r.trace)
    (base / "qa-movimientos.json").write_text(
        json.dumps(qa_mov, indent=2, ensure_ascii=False), encoding="utf-8")
    return {"ok": qa_post["veredicto"] == "ORO" and informe_tecnico["ok"]
            and qa_mov["ok"], "qa_movimientos": qa_mov, "salida": str(salida),
            "bytes": salida.stat().st_size, "frames": total,
            "qa_notas": [n["nota"] for n in notas], "puerta_qa": puerta,
            "hook_frame0": hook, "sincronizacion_fuente": sincronizacion["fuente"],
            "sincronizacion_estimada": sincronizacion["estimado"],
            "qa_postrender": qa_post, "qa_tecnico": informe_tecnico,
            "fondo_vivido_por_escena": r.fondo_stats,
            "gloria_ocupacion_por_escena": r.gloria_ocupacion,
            "gloria_bloqueos": r.gloria_bloqueos,
            "objeto_rostro": r.objeto_rostro}


def main() -> int:
    ap = argparse.ArgumentParser(description="Render integrado Kingdoms")
    ap.add_argument("produccion")
    ap.add_argument("--voz", required=True)
    ap.add_argument("--salida", required=True)
    ap.add_argument("--duracion", type=float, required=True)
    args = ap.parse_args()
    base = pathlib.Path(args.produccion)
    resultado = renderizar(base, pathlib.Path(args.voz), pathlib.Path(args.salida), args.duracion)
    print(json.dumps(resultado, indent=2, ensure_ascii=False))
    return 0 if resultado["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
