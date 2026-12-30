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

W, H, FPS = 1080, 1920, 30
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"
ORIGENES_GENERADOS = {"flow_declarado", "hf_declarado"}


def gate_inventario(inventory: dict) -> list[str]:
    errores = []
    for clave, res in inventory.get("resources", {}).items():
        origen = res.get("origen", "museo")
        if origen in ORIGENES_GENERADOS:
            if res.get("qa_visual", 0) < 8:
                errores.append(f"{clave}: {origen} sin QA visual 8+ declarado")
        elif "flow" in str(res.get("fuente", "")).casefold() or "generado" in str(res.get("licencia", "")).casefold():
            errores.append(f"{clave}: generado sin marca flow_declarado/hf_declarado")
    return errores


class Render:
    def __init__(self, base: pathlib.Path, timeline: dict, inventory: dict):
        self.base, self.timeline = base, timeline
        self.assets, self.originales = {}, {}
        for res in inventory["resources"].values():
            self.assets[res["nombre"]] = res["asset"]
            self.originales[res["nombre"]] = res.get("original") or res["asset"]
        self.cache, self.resize_cache, self.fondo_cache = {}, {}, {}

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
    def spring(p):
        p = min(1.0, max(0.0, p))
        return 1 - math.exp(-6 * p) * math.cos(9 * p)

    @staticmethod
    def paste(canvas, im, x, y, opacity=1.0):
        if opacity < 1.0:
            im = im.copy()
            im.putalpha(im.getchannel("A").point(lambda v: int(v * opacity)))
        canvas.alpha_composite(im, (round(x), round(y)))

    def personaje(self, canvas, actor, t_local, dur):
        nombre, zona, anim = actor["nombre"], actor["pos"]["zona"], actor["animacion"]
        if nombre not in self.resize_cache:
            base = self.img(self.assets[nombre])
            bbox = base.getchannel("A").getbbox()
            self.resize_cache[nombre] = base.crop(bbox) if bbox else base
        im = self.resize_cache[nombre]
        alto_base = 1344 if zona == "centro" else 1060  # 70% / 55% del alto
        entrada = self.spring(t_local / 0.65)
        punch = 1 + 0.035 * math.exp(-((t_local - dur * 0.55) ** 2) / 0.08)
        alto = round(alto_base * (0.86 + 0.14 * entrada) * punch
                     * (1 + 0.006 * math.sin(t_local * 2.2)))  # bob: nada quieto
        clave = (nombre, round(alto / 8) * 8)
        if clave not in self.resize_cache:
            self.resize_cache[clave] = im.resize(
                (round(im.width * clave[1] / im.height), clave[1]), Image.LANCZOS)
        r = self.resize_cache[clave]
        cx = {"centro": 540, "izquierda": 285, "derecha": 835}.get(zona, 540)
        if anim == "avanza":
            cx += round((1 - entrada) * 200)
        if anim in ("desplaza", "crece"):
            cx -= round((1 - entrada) * 120)
        opacity = 1.0
        if actor.get("sale"):
            cx -= round(max(0, t_local - (dur - 1.4)) * 130)
            opacity = max(0.0, 1 - max(0, t_local - (dur - 1.2)) / 1.2)
        pies = 1710 + round(7 * math.sin(t_local * 1.9))
        sombra = Image.new("RGBA", r.size, (0, 0, 0, 0))
        sombra.putalpha(r.getchannel("A").point(lambda v: int(v * 0.45))
                        .filter(ImageFilter.GaussianBlur(14)))
        self.paste(canvas, sombra, cx - r.width / 2 + 16, pies - r.height + 18, opacity)
        self.paste(canvas, r, cx - r.width / 2, pies - r.height, opacity)
        return {"nombre": nombre, "caja": {"x": cx - r.width // 2, "y": pies - r.height,
                                           "ancho": r.width, "alto": r.height}}

    def gloria(self, canvas, actor, t_local):
        im = self.img(self.originales[actor["nombre"]]).convert("RGB")
        ancho = 620
        alto = min(round(im.height * ancho / im.width), 470)
        ancho = round(im.width * alto / im.height)
        entrada = self.spring(t_local / 0.7)
        escala = 0.9 + 0.1 * entrada
        r = im.resize((round(ancho * escala), round(alto * escala)), Image.LANCZOS).convert("RGBA")
        cx = 300 if actor["pos"]["zona"] == "izquierda" else 780
        cy = 545 + round(8 * math.sin(t_local * 1.6 + 1))
        marco = Image.new("RGBA", (r.width + 16, r.height + 16), (245, 238, 220, 255))
        self.paste(canvas, marco, cx - marco.width / 2, cy - marco.height / 2, min(1, entrada + 0.55))
        self.paste(canvas, r, cx - r.width / 2, cy - r.height / 2, min(1, entrada + 0.55))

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
        self.paste(canvas, capa, (W - capa.width) / 2, 78)

    def frame(self, t):
        escenas = self.timeline["escenas"]
        idx = max(i for i, e in enumerate(escenas) if t >= e["inicio"])
        e = escenas[idx]
        dur = e["fin"] - e["inicio"]
        t_local = t - e["inicio"]
        p = t_local / dur if dur else 0
        fondo_nombre = next((a["nombre"] for a in e["actores"] if a["tipo"] == "lugar"),
                            e["actores"][0]["nombre"])
        clave_f = (fondo_nombre, round(p * 12))
        if clave_f not in self.fondo_cache:
            f = self.cover(self.img(self.originales[fondo_nombre]),
                           zoom=1.02 + 0.07 * p, shift=round(26 * math.sin(p * math.pi)))
            f = f.filter(ImageFilter.GaussianBlur(5))
            f = ImageEnhance.Brightness(f).enhance(0.52)
            self.fondo_cache[clave_f] = ImageEnhance.Color(f).enhance(0.9)
        canvas = self.fondo_cache[clave_f].convert("RGBA")
        if "vineta" not in self.fondo_cache:
            vig = Image.new("L", (W, H), 0)
            ImageDraw.Draw(vig).ellipse((-320, -420, W + 320, H + 420), fill=255)
            self.fondo_cache["vineta"] = Image.eval(vig.filter(ImageFilter.GaussianBlur(180)),
                                                    lambda v: 255 - v)
        canvas.paste(Image.new("RGBA", (W, H), (0, 0, 0, 150)), (0, 0), self.fondo_cache["vineta"])
        for actor in e["actores"]:
            if actor["tipo"] == "lugar":
                self.gloria(canvas, actor, t_local)
        for actor in e["actores"]:
            if actor["tipo"] == "personaje":
                self.personaje(canvas, actor, t_local, dur)
        tit = next((a["titulo"] for a in e["actores"] if a["tipo"] == "titulo"), None)
        if tit:
            self.titulo(canvas, tit, t_local)
        return canvas.convert("RGB")


def renderizar(base: pathlib.Path, voz: pathlib.Path, salida: pathlib.Path,
               duracion: float) -> dict:
    inventory = json.loads((base / "inventory.json").read_text(encoding="utf-8"))
    errores = gate_inventario(inventory)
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
    bloqueadas = [n for n in notas if n["veredicto"] == "BLOQUEADO"]
    if bloqueadas:
        return {"ok": False, "errores": [f"QA visual bloqueado: {n['errores']}" for n in bloqueadas],
                "qa": notas}
    os.environ["TMPDIR"] = os.path.expanduser("~/workspace/tmp-render")
    pathlib.Path(os.environ["TMPDIR"]).mkdir(parents=True, exist_ok=True)
    r = Render(base, timeline, inventory)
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
    return {"ok": proc.returncode == 0, "salida": str(salida),
            "bytes": salida.stat().st_size if salida.exists() else 0,
            "frames": total, "qa_notas": [n["nota"] for n in notas]}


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
