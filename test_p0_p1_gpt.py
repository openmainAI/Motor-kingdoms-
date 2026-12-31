"""P0/P1 auditoria GPT: huella, silueta, reposo estable, QA medido."""
import inspect, pathlib, tempfile, unittest
from PIL import Image, ImageDraw, ImageEnhance
import director_visual, movimientos, render, repeticion, urraca


def _obra(path, semilla=0, recolor=False):
    im = Image.new("RGB", (400, 500), (30 + semilla, 25, 60))
    d = ImageDraw.Draw(im)
    for i in range(8):
        alto = (i + 1) * 55 if not semilla else ((i * 37 + semilla) % 8 + 1) * 55
        d.rectangle((i * 50, 500 - alto, i * 50 + 48, 500),
                    fill=(200 - i * 18, 90 + i * 12, 40))
    if recolor:
        im = ImageEnhance.Color(im).enhance(1.3).resize((300, 375))
    im.save(path)


class TestP0Huella(unittest.TestCase):
    def test_misma_obra_disfrazada_bloquea_y_continuidad_pasa(self):
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            _obra(base / "a.jpg"); _obra(base / "b.jpg", recolor=True)
            _obra(base / "c.jpg", semilla=90)
            inv = {"resources": {}, "fondos_por_escena": {
                "0": {"path": "a.jpg"}, "1": {"path": "b.jpg"}}}
            self.assertTrue(any("huella" in e for e in
                                repeticion.errores_repeticion(inv, base=base)))
            inv["fondos_por_escena"] = {
                "0": {"path": "a.jpg", "continuidad_declarada": True},
                "1": {"path": "b.jpg", "continuidad_declarada": True}}
            self.assertFalse(any("huella" in e for e in
                                 repeticion.errores_repeticion(inv, base=base)))
            inv["fondos_por_escena"] = {"0": {"path": "a.jpg"},
                                        "1": {"path": "c.jpg"}}
            self.assertFalse(any("huella" in e for e in
                                 repeticion.errores_repeticion(inv, base=base)))


class TestP0SiluetaReposo(unittest.TestCase):
    def test_rectangulo_y_fantasma_rechazados(self):
        with tempfile.TemporaryDirectory() as td:
            rect = pathlib.Path(td) / "rect.png"
            Image.new("RGBA", (200, 300), (180, 40, 40, 255)).save(rect)
            self.assertFalse(urraca.recorte_impecable(rect, tipo="personaje")["impecable"])
            fant = pathlib.Path(td) / "fant.png"
            im = Image.new("RGBA", (200, 300), (0, 0, 0, 0))
            ImageDraw.Draw(im).ellipse((40, 20, 160, 280), fill=(180, 40, 40, 90))
            im.save(fant)
            self.assertFalse(urraca.recorte_impecable(fant)["impecable"])

    def test_sin_oscilacion_automatica_en_render(self):
        src = inspect.getsource(render)
        self.assertNotIn("math.sin", src)  # bob/deriva/flotacion fuera

    def test_entrada_amortiguada_sin_rebote(self):
        vals = [render.Render.spring(p / 20) for p in range(21)]
        self.assertEqual(vals, sorted(vals))
        self.assertLessEqual(max(vals), 1.0)

    def test_parallax_monotono_por_profundidad(self):
        sel = movimientos.seleccionar(1, 7, "guerra", [
            {"tipo": "lugar"}, {"tipo": "personaje"}, {"tipo": "personaje"}])
        xs = [movimientos.parametros_frame(sel, t, 5.0, 1)["parallax_px"]
              for t in (0.0, 1.25, 2.5, 3.75, 5.0)]
        for capa in ("fondo", "gloria", "personaje"):
            serie = [x[capa] for x in xs]
            self.assertEqual(serie, sorted(serie), capa)
        self.assertLess(abs(xs[-1]["fondo"]), abs(xs[-1]["personaje"]))


class TestP1QAMovimiento(unittest.TestCase):
    def _trace(self, cajas):
        return [{"t": i / 10, "escena": 0, "movimientos": {"ids": ["M3"]},
                 "personajes": [{"nombre": "Urraca", "caja": c}]}
                for i, c in enumerate(cajas)]

    def test_reposo_estable_pasa_y_deriva_bloquea(self):
        plan = {"escenas": [{"escena": 0, "movimientos": [{"id": "M3"}]}]}
        estable = [{"x": 300, "y": 400, "ancho": 400, "alto": 1200}] * 40
        self.assertTrue(movimientos.qa_movimiento_medido(
            plan, self._trace(estable))["ok"])
        deriva = [{"x": 300 + (i % 20) * 6, "y": 400, "ancho": 400,
                   "alto": 1200} for i in range(40)]
        qa = movimientos.qa_movimiento_medido(plan, self._trace(deriva))
        self.assertFalse(qa["ok"])
        self.assertIn("amplitud_reposo_x_px",
                      qa["metricas"][0]["Urraca"])

    def test_salto_escala_y_velocidad_bloquean(self):
        plan = {"escenas": [{"escena": 0, "movimientos": [{"id": "M3"}]}]}
        cajas = [{"x": 300, "y": 400, "ancho": 400, "alto": 1200}] * 20 + \
                [{"x": 700, "y": 400, "ancho": 400, "alto": 1500}] * 20
        self.assertFalse(movimientos.qa_movimiento_medido(
            plan, self._trace(cajas))["ok"])

    def test_director_sin_deriva_en_reposo(self):
        sem = director_visual.analizar_beat("Urraca hereda Leon", [])
        self.assertNotIn("deriva", sem["camara"])


if __name__ == "__main__":
    unittest.main()


class TestHuellaEspejoRecorte(unittest.TestCase):
    def test_espejada_y_recortada_bloquean(self):
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td); _obra(base / "a.jpg")
            im = Image.open(base / "a.jpg")
            im.transpose(Image.FLIP_LEFT_RIGHT).save(base / "espejo.jpg")
            w, h = im.size
            im.crop((int(w*.1), int(h*.1), int(w*.9), int(h*.9))).save(base / "recorte.jpg")
            for disfraz in ("espejo.jpg", "recorte.jpg"):
                inv = {"resources": {}, "fondos_por_escena": {
                    "0": {"path": "a.jpg"}, "1": {"path": disfraz}}}
                self.assertTrue(any("huella" in e for e in
                    repeticion.errores_repeticion(inv, base=base)), disfraz)


class TestAnatomia(unittest.TestCase):
    def _personaje(self, path, con_rostro=True, con_manos=True):
        im = Image.new("RGBA", (300, 700), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.polygon([(90,180),(210,180),(250,690),(50,690)], fill=(120,30,40,255))
        d.rectangle((70,300,230,520), fill=(40,60,140,255))
        if con_rostro:
            d.ellipse((110,30,190,150), fill=(222,172,138,255))
        if con_manos:
            d.ellipse((55,430,95,500), fill=(222,172,138,255))
            d.ellipse((205,430,245,500), fill=(222,172,138,255))
        im.save(path)
    def test_personaje_completo_pasa_y_sin_rostro_bloquea(self):
        with tempfile.TemporaryDirectory() as td:
            ok = pathlib.Path(td)/"ok.png"; self._personaje(ok)
            self.assertTrue(urraca.qa_rostro_manos_vestuario(ok)["ok"])
            mal = pathlib.Path(td)/"mal.png"; self._personaje(mal, con_rostro=False)
            qa = urraca.qa_rostro_manos_vestuario(mal)
            self.assertFalse(qa["ok"]); self.assertTrue(any("rostro" in e for e in qa["errores"]))
            sin_manos = pathlib.Path(td)/"sm.png"; self._personaje(sin_manos, con_manos=False)
            self.assertFalse(urraca.qa_rostro_manos_vestuario(sin_manos)["ok"])
