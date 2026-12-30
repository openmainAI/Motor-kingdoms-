"""Pruebas de las 5 mejoras motor v6 (banco, proveedores, timestamps, QA, render)."""
import pathlib, tempfile, unittest
from PIL import Image, ImageDraw

import banco, preparador, qa_visual, render, timestamps_palabra


class BancoTests(unittest.TestCase):
    def test_quemado_no_se_repite(self):
        with tempfile.TemporaryDirectory() as td:
            img = pathlib.Path(td) / "x.jpg"
            Image.new("RGB", (100, 100), (10, 20, 30)).save(img)
            viejo = banco.INDICE
            banco.INDICE = pathlib.Path(td) / "indice.json"
            banco.BANCO_DIR = pathlib.Path(td)
            try:
                e = banco.registrar(recurso="Prueba", obra="Obra", autor="Autor",
                                    licencia="Public domain", fuente_url="https://example.org",
                                    archivo=img, usado_en=["reel-a"])
                self.assertEqual(banco.disponibles("Prueba", "reel-b"), [])
                self.assertEqual(len(banco.disponibles("Prueba", "reel-a")), 1)
                self.assertEqual(banco.sha_quemado(e["sha256"], "reel-b"), ["reel-a"])
            finally:
                banco.INDICE = viejo

    def test_flow_exige_qa8(self):
        with tempfile.TemporaryDirectory() as td:
            img = pathlib.Path(td) / "x.jpg"
            Image.new("RGB", (100, 100)).save(img)
            with self.assertRaises(ValueError):
                banco.registrar(recurso="P", obra="O", autor="A", licencia="generado",
                                fuente_url="", archivo=img, origen="flow_declarado", qa_visual=7)


class ProveedoresTests(unittest.TestCase):
    def test_proveedores_existen_y_hosts(self):
        nombres = [preparador.ArtInstituteChicagoProvider.name,
                   preparador.SmithsonianProvider.name,
                   preparador.RijksmuseumProvider.name]
        self.assertEqual(len(nombres), 3)
        for host in ("www.artic.edu", "ids.si.edu", "iiif.micr.io"):
            self.assertIn(host, preparador.ALLOWED_DOWNLOAD_HOSTS)

    def test_identidad_karel_v(self):
        self.assertTrue(preparador.identidad_ok(
            "carlos", "Allegorie op de troonsafstand van keizer Karel v te Brussel"))


class QaVisualTests(unittest.TestCase):
    def test_halo_rechazado(self):
        with tempfile.TemporaryDirectory() as td:
            p = pathlib.Path(td) / "halo.png"
            im = Image.new("RGBA", (600, 900), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            d.ellipse((150, 100, 450, 800), fill=(255, 255, 255, 120))
            d.ellipse((200, 150, 400, 750), fill=(120, 80, 40, 255))
            im.save(p)
            r = qa_visual.evaluar_escena([{"nombre": "P", "recorte_png": str(p),
                                           "caja": {"x": 280, "y": 400, "ancho": 520, "alto": 1344}}])
            self.assertEqual(r["veredicto"], "BLOQUEADO")

    def test_escena_oro_y_encime(self):
        r = qa_visual.evaluar_escena([
            {"nombre": "P", "caja": {"x": 280, "y": 400, "ancho": 520, "alto": 1344}},
            {"nombre": "R", "caja": {"x": 300, "y": 500, "ancho": 500, "alto": 1200}}])
        self.assertEqual(r["veredicto"], "BLOQUEADO")


class TimestampsTests(unittest.TestCase):
    def test_nombrar(self):
        palabras = [{"palabra": "Juana", "inicio": 1.5, "fin": 1.9},
                    {"palabra": "Felipe", "inicio": 4.2, "fin": 4.6}]
        self.assertEqual(timestamps_palabra.nombrar(palabras, ["Juana", "Carlos"]),
                         {"Juana": 1.5, "Carlos": None})


class RenderGateTests(unittest.TestCase):
    def test_gate_flow_sin_qa_bloquea(self):
        inv = {"resources": {"juana": {
            "nombre": "Juana", "asset": "juana.png",
            "origen": "flow_declarado", "qa_visual": 7,
            "visual_contract": {
                "render_style": "historical_oil",
                "source_kind": "google_flow_oil", "provider": "Google Flow",
                "prompt_sha256": "d" * 64, "generation_declared": True,
                "vector_art": False, "modern_photo": False,
                "digital_flat": False, "cgi_3d": False,
                "style_score": 9.2, "reviewer": "Muse",
                "reviewed_asset_sha256": "e" * 64}}}}
        self.assertTrue(render.gate_inventario(inv))
        inv["resources"]["juana"]["qa_visual"] = 9
        self.assertEqual(render.gate_inventario(inv), [])


if __name__ == "__main__":
    unittest.main()
