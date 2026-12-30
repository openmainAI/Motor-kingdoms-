"""v11: generado declarado honesto + cuerpo completo Flow aportado."""
import hashlib
import unittest

from oleo_estricto import validar_recurso, _contrato_errores


def _contrato(kind, provider, **extra):
    base = {"render_style": "historical_oil", "source_kind": kind,
            "provider": provider, "generation_declared": True,
            "vector_art": False, "modern_photo": False,
            "digital_flat": False, "cgi_3d": False,
            "style_score": 9.2, "reviewer": "Muse",
            "reviewed_asset_sha256": "x" * 64}
    base.update(extra)
    return base


class TestGeneradoDeclarado(unittest.TestCase):
    def test_estilo_generado_declarado_con_qa8(self):
        self.assertEqual([], validar_recurso(
            "Boabdil", {"estilo": "generado_declarado",
                        "asset": "a.png", "qa_visual": 9.0}))

    def test_generado_sin_qa_bloquea(self):
        self.assertTrue(validar_recurso(
            "Boabdil", {"estilo": "generado_declarado", "asset": "a.png"}))

    def test_contrato_aportado_sin_inventar_flow(self):
        contrato = _contrato(
            "generated_oil_declared",
            "Aportado por Alejandro (generado declarado, "
            "herramienta no confirmada)",
            reference_sha256=hashlib.sha256(b"grabado").hexdigest())
        self.assertEqual([], _contrato_errores("Boabdil", contrato,
                                               "a.png", None))

    def test_contrato_aportado_sin_referencia_bloquea(self):
        contrato = _contrato("generated_oil_declared", "Aportado")
        self.assertTrue(_contrato_errores("Boabdil", contrato,
                                          "a.png", None))

    def test_flow_declarado_cuerpo_completo(self):
        contrato = _contrato("google_flow_oil", "Google Flow",
                             prompt_sha256="y" * 64)
        self.assertEqual([], _contrato_errores("Boabdil", contrato,
                                               "a.png", None))


if __name__ == "__main__":
    unittest.main()
