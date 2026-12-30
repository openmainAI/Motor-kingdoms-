import unittest
from PIL import Image
import oleo_estricto, render, director_visual


def contrato(**kw):
    c = {"render_style": "historical_oil", "source_kind": "museum_oil",
         "medium": "óleo sobre lienzo", "source_url": "https://example.org/obra",
         "rights_status": "verified", "vector_art": False,
         "modern_photo": False, "digital_flat": False, "cgi_3d": False,
         "style_score": 9.2, "reviewer": "Muse",
         "reviewed_asset_sha256": "a" * 64}
    c.update(kw)
    return c


def inv(recurso):
    base = {"asset": "escudo.png", "visual_contract": contrato()}
    base.update(recurso)
    return {"resources": {"escudo": {"nombre": "Escudo", **base}}}


class OleoEstrictoTests(unittest.TestCase):
    def test_vector_rechazado(self):
        errores = render.gate_inventario(inv({"estilo": "vector"}))
        self.assertTrue(any("Escudo" in e and "vector" in e for e in errores))

    def test_escudo_vector_v05_bloqueado(self):
        # evidencia v05: escudo SVG vector moderno aunque se llame exacto
        errores = render.gate_inventario(inv({
            "estilo": "oleo_museo",
            "source_url": "https://commons.wikimedia.org/wiki/File:Arms_of_the_Catholic_Monarchs_(1492-1504).svg"}))
        self.assertTrue(any("vectorial" in e for e in errores))

    def test_foto_moderna_rechazada(self):
        self.assertTrue(render.gate_inventario(inv({"estilo": "foto_moderna"})))
        self.assertTrue(render.gate_inventario(inv({"estilo": "fondo_azul_digital"})))

    def test_sin_estilo_rechazado(self):
        errores = render.gate_inventario(inv({}))
        self.assertTrue(any("sin estilo declarado" in e for e in errores))

    def test_flow_declarado_aceptado_con_qa(self):
        flow = contrato(source_kind="google_flow_oil", provider="Google Flow",
                        prompt_sha256="b" * 64, generation_declared=True)
        self.assertEqual(render.gate_inventario(
            inv({"origen": "flow_declarado", "qa_visual": 9,
                 "visual_contract": flow})), [])
        self.assertTrue(render.gate_inventario(
            inv({"origen": "flow_declarado", "qa_visual": 7,
                 "visual_contract": flow})))

    def test_oleo_museo_aceptado(self):
        self.assertEqual(render.gate_inventario(
            inv({"estilo": "oleo_museo", "asset": "escudo.png"})), [])
        self.assertEqual(render.gate_inventario(
            inv({"estilo": "representacion_epoca"})), [])

    def test_fondo_sin_estilo_bloquea(self):
        i = inv({"estilo": "oleo_museo"})
        i["fondos_por_escena"] = {"5": {"path": "exilio.jpg",
                                        "visual_contract": contrato()}}
        self.assertTrue(any("fondo escena 5" in e
                            for e in render.gate_inventario(i)))

    def test_director_prompt_flow_si_falta(self):
        guion = ('[00.0] VOZ: "Fernando avanza, castillo tras castillo."\n'
                 '  LLAMA personaje:Fernando zona=derecha entra=avanza\n')
        p = director_visual.plan(guion, {"resources": {}})
        comps = p["escenas"][0]["complementarios"]
        self.assertTrue(any("prompt_flow_oleo" in c and
                            "Oil painting" in c["prompt_flow_oleo"]
                            for c in comps))

    def test_senales_azul_digital(self):
        im = Image.new("RGB", (200, 200), (30, 120, 255))
        self.assertTrue(oleo_estricto.senales_visuales(im)["azul_digital_extremo"])


if __name__ == "__main__":
    unittest.main()
