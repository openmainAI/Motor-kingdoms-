import pathlib, tempfile, unittest
from PIL import Image, ImageDraw
import urraca

class UrracaTests(unittest.TestCase):
    def _png(self, size, dibujo):
        d = tempfile.mkdtemp(); p = pathlib.Path(d) / "r.png"
        im = Image.new("RGBA", size, (0, 0, 0, 0)); dibujo(ImageDraw.Draw(im)); im.save(p); return p
    def test_01_cuerpo_completo_rankea_sobre_busto(self):
        completo = self._png((400, 1200), lambda d: d.rectangle((150, 20, 250, 1180), fill=(90, 60, 40, 255)))
        busto = self._png((900, 1000), lambda d: d.ellipse((100, 50, 800, 950), fill=(90, 60, 40, 255)))
        self.assertEqual(urraca.clasificar_recorte(completo)["clase"], "cuerpo_completo")
        b = urraca.clasificar_recorte(busto)
        self.assertEqual(b["clase"], "busto"); self.assertTrue(b["exige_ocultar_corte"])
        orden = urraca.rankear_candidatos([
            {"title": "Portrait bust", "height_real": 3000, "width_real": 2400},
            {"title": "Full length standing", "height_real": 3000, "width_real": 1400}])
        self.assertIn("Full length", orden[0]["title"])
    def test_02_gloria_sin_marco(self):
        self.assertTrue(urraca.gloria_ok({"nombre": "Leon"})["ok"])
        self.assertFalse(urraca.gloria_ok({"nombre": "Leon", "marco_rectangular": True})["ok"])
    def test_05_fondo_nitido_y_quemado(self):
        self.assertTrue(urraca.fondo_ok(2600, 1800)["nitido"])
        self.assertFalse(urraca.fondo_ok(1000, 647)["nitido"])
        self.assertFalse(urraca.fondo_ok(2600, 1800, "abc", ["abc"])["ok"])
    def test_06_hook_frame0(self):
        self.assertTrue(urraca.hook_frame0("1109", 0.70)["ok"])
        self.assertFalse(urraca.hook_frame0("", 0.70)["ok"])
        self.assertFalse(urraca.hook_frame0("1109", 0.40)["ok"])
    def test_07_puerta_qa90(self):
        self.assertEqual(urraca.puerta_qa([95, 92])["veredicto"], "ORO")
        self.assertEqual(urraca.puerta_qa([88, 87])["veredicto"], "MEJORAR")
        self.assertEqual(urraca.puerta_qa([95, 80])["veredicto"], "BLOQUEADO")

    def test_08_todo_impecable_todo_recortado(self):
        tarjeta = self._png((600, 800), lambda d: d.rectangle((0, 0, 600, 800), fill=(200, 180, 150, 255)))
        self.assertFalse(urraca.recorte_impecable(tarjeta)["impecable"])
        silueta = self._png((600, 1000), lambda d: d.ellipse((150, 50, 450, 950), fill=(90, 60, 40, 255)))
        self.assertTrue(urraca.recorte_impecable(silueta)["impecable"])
        fantasma = self._png((600, 1000), lambda d: d.ellipse((150, 50, 450, 950), fill=(90, 60, 40, 120)))
        self.assertFalse(urraca.recorte_impecable(fantasma)["impecable"])
        roto = self._png((800, 1000), lambda d: (d.ellipse((50, 50, 350, 950), fill=(90,60,40,255)),
                                                 d.ellipse((450, 50, 750, 950), fill=(90,60,40,255))))
        self.assertFalse(urraca.recorte_impecable(roto)["impecable"])

if __name__ == "__main__":
    unittest.main()
