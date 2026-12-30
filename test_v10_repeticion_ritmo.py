import unittest
import repeticion, render, qa_postrender

def inv(fondos, variantes):
    return {"fondos_por_escena": {str(i): {"path": f, "shift": 0, "zoom": 1}
                                  for i, f in enumerate(fondos)},
            "resources": {"boabdil": {"nombre": "Boabdil",
                "variantes_por_escena": {str(i): v for i, v in enumerate(variantes)},
                "encuadres_por_escena": {}}}}

class TestV10(unittest.TestCase):
    def test_fondo_repetido_seguido_bloquea(self):
        self.assertTrue(repeticion.errores_repeticion(inv(["a", "a"], ["x", "y"])))
    def test_variante_repetida_seguida_bloquea(self):
        self.assertTrue(repeticion.errores_repeticion(inv(["a", "b"], ["x", "x"])))
    def test_reuso_total_limitado(self):
        self.assertTrue(repeticion.errores_repeticion(
            inv(["a", "b", "a", "c", "a"], ["x", "y", "x", "y", "x"])))
    def test_sin_repeticion_ok(self):
        self.assertEqual([], repeticion.errores_repeticion(
            inv(["a", "b", "c"], ["x", "y", "x"])))
    def test_zona_facial_por_clase(self):
        caja = {"x": 0, "y": 0, "ancho": 200, "alto": 1000}
        self.assertEqual(400, render.caja_rostro(caja)["alto"])  # sin clase=busto
        self.assertEqual(400, render.caja_rostro(caja, "busto")["alto"])
        self.assertEqual(120, render.caja_rostro(caja, "cuerpo_completo")["alto"])
        self.assertAlmostEqual(110, render.caja_rostro(caja)["ancho"])  # 55%
        self.assertEqual(render.caja_rostro(caja, "busto"),
                         qa_postrender.caja_rostro(caja, "busto"))
    def test_muestra_invasora_con_fase(self):
        trace = [{"t": 1.0, "escena": 0,
                  "personajes": [{"nombre": "Boabdil",
                                  "caja": {"x": 400, "y": 400, "ancho": 200, "alto": 500, "clase": "busto"}}],
                  "objetos": [{"nombre": "Escudo", "fase": "entrada",
                               "caja": {"x": 450, "y": 450, "ancho": 100, "alto": 100}}]}]
        r = qa_postrender.inspeccion_temporal_rostro(trace)
        self.assertFalse(r["ok"])
        self.assertEqual("entrada", r["invasiones"][0]["fase"])

if __name__ == "__main__":
    unittest.main()
