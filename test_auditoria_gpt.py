"""Regresion auditoria GPT 30 dic 2026: contrato oleo, gloria, rostro,
variantes, QA oro y fondo HD que bloquea."""
import hashlib, pathlib, tempfile, unittest
from PIL import Image
import oleo_estricto, render, urraca
from test_oleo_estricto import contrato


def _inv_con_archivo(td, contrato_kw=None, estilo="oleo_museo", nombre="Escudo"):
    asset = pathlib.Path(td) / "escudo.png"
    Image.new("RGBA", (60, 80), (120, 40, 30, 255)).save(asset)
    c = contrato(reviewed_asset_sha256=hashlib.sha256(
        asset.read_bytes()).hexdigest(), **(contrato_kw or {}))
    inv = {"resources": {"e": {"nombre": nombre, "tipo": "objeto",
                               "estilo": estilo, "asset": "escudo.png",
                               "visual_contract": c}}}
    return inv, asset


class AuditoriaGptTests(unittest.TestCase):
    def test_rechaza_escudo_vector_boabdil_v05(self):
        with tempfile.TemporaryDirectory() as td:
            inv, _ = _inv_con_archivo(td, {"vector_art": True})
            inv["resources"]["e"]["source_url"] = (
                "https://commons.wikimedia.org/wiki/File:"
                "Arms_of_the_Catholic_Monarchs_(1492-1504).svg")
            errores = render.gate_inventario(inv, pathlib.Path(td))
            self.assertTrue(any("Escudo" in e for e in errores), errores)

    def test_rechaza_asset_sin_contrato_oleo(self):
        with tempfile.TemporaryDirectory() as td:
            inv, _ = _inv_con_archivo(td)
            del inv["resources"]["e"]["visual_contract"]
            self.assertTrue(any("visual_contract" in e for e in
                                render.gate_inventario(inv, pathlib.Path(td))))

    def test_rechaza_sha_no_aprobado(self):
        with tempfile.TemporaryDirectory() as td:
            inv, asset = _inv_con_archivo(td)
            with open(asset, "ab") as f:
                f.write(b"x")  # un byte tras la revision
            self.assertTrue(any("SHA distinto" in e for e in
                                render.gate_inventario(inv, pathlib.Path(td))))

    def test_acepta_google_flow_oleo_declarado(self):
        with tempfile.TemporaryDirectory() as td:
            inv, _ = _inv_con_archivo(td, {
                "source_kind": "google_flow_oil", "provider": "Google Flow",
                "prompt_sha256": "c" * 64, "generation_declared": True,
                "style_score": 9.0}, estilo="flow_declarado")
            inv["resources"]["e"]["qa_visual"] = 9
            self.assertEqual(render.gate_inventario(inv, pathlib.Path(td)), [])
            inv["resources"]["e"]["visual_contract"]["style_score"] = 8.5
            self.assertTrue(render.gate_inventario(inv, pathlib.Path(td)))

    def test_rechaza_fondo_baja_resolucion(self):
        with tempfile.TemporaryDirectory() as td:
            inv, _ = _inv_con_archivo(td)
            fondo = pathlib.Path(td) / "fondo.jpg"
            Image.new("RGB", (1000, 647), (90, 70, 50)).save(fondo)
            inv["fondos_por_escena"] = {"0": {
                "path": "fondo.jpg", "estilo": "flow_declarado", "qa_visual": 9,
                "escenario_vacio": True, "sin_personajes": True,
                "visual_contract": contrato(source_kind="google_flow_oil",
                    provider="Google Flow", prompt_sha256="x", generation_declared=True,
                    escenario_vacio=True, sin_personajes=True,
                    reviewed_asset_sha256=hashlib.sha256(
                    fondo.read_bytes()).hexdigest())}}
            errores = render.gate_inventario(inv, pathlib.Path(td))
            self.assertTrue(any("BLOQUEA" in e for e in errores), errores)

    def test_rechaza_recorte_con_halo(self):
        with tempfile.TemporaryDirectory() as td:
            ruta = pathlib.Path(td) / "halo.png"
            im = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
            for y in range(200):
                for x in range(200):
                    if 60 < x < 140 and 40 < y < 180:
                        im.putpixel((x, y), (100, 60, 40, 255))
                    elif 40 < x < 160 and 20 < y < 195:
                        im.putpixel((x, y), (255, 255, 255, 120))
            im.save(ruta)
            self.assertFalse(urraca.recorte_impecable(ruta)["impecable"])

    def test_rechaza_objeto_sobre_rostro(self):
        personaje = {"x": 300, "y": 600, "ancho": 480, "alto": 1200}
        objeto = {"x": 420, "y": 650, "ancho": 300, "alto": 400}
        caja, recolocado, invade = render.recolocar_objeto_fuera_rostro(
            objeto, [personaje])
        self.assertTrue(recolocado or invade)
        if recolocado:
            self.assertFalse(render._intersecta(
                caja, render.caja_rostro(personaje)))

    def test_gloria_ocupa_mas_del_75_por_ciento(self):
        self.assertGreaterEqual(render.GLORIA_ANCHO, 821)
        self.assertGreater(render.GLORIA_ANCHO / render.W, 0.75)

    def test_mejorar_no_es_oro(self):
        puerta = urraca.puerta_qa([88, 89, 87])
        self.assertEqual(puerta["veredicto"], "MEJORAR")
        self.assertNotEqual(puerta["veredicto"], "ORO")

    def test_variantes_por_escena(self):
        res = {"asset": "retrato.png",
               "variantes_por_escena": {"2": "caballo.png", "4": "caballo.png"}}
        self.assertEqual(render.variante_para_escena(res, 0), "retrato.png")
        self.assertEqual(render.variante_para_escena(res, 2), "caballo.png")

    def test_alto_objeto_por_tipo(self):
        self.assertNotEqual(render.alto_objeto("Escudo", {}),
                            render.alto_objeto("Espada", {}))
        self.assertEqual(render.alto_objeto("Escudo", {"alto": 620}), 620)


class IntencionEscenaTests(unittest.TestCase):
    def test_escena_sin_intencion_no_es_oro(self):
        import qa_postrender
        pobre = {"actores": [{"tipo": "personaje", "nombre": "X"}]}
        r = qa_postrender.escena_con_intencion(pobre, {})
        self.assertFalse(r["ok"]); self.assertIn("profundidad", r["faltan"])
        rica = {"actores": [
            {"tipo": "personaje", "nombre": "X", "animacion": "crece"},
            {"tipo": "lugar", "nombre": "Alhambra"},
            {"tipo": "objeto", "nombre": "Escudo"},
            {"tipo": "titulo", "nombre": "t"}]}
        plan = {"obligatorios": [{"entidad": "X", "funcion": "nombrado"}],
                "complementarios": [{"tipo": "heraldica"}],
                "evolucion_protagonista": {"escala": 1.0}}
        self.assertTrue(qa_postrender.escena_con_intencion(rica, plan)["ok"])


if __name__ == "__main__":
    unittest.main()
