import unittest
import director_visual as d
import qa_postrender as qa
import render as r

class TestNarrativa(unittest.TestCase):
    def test_entrega_realizada(self):
        s = d.analizar_beat("Boabdil entregó las llaves de Granada",
            [{"nombre":"Boabdil","tipo":"personaje"}])
        self.assertEqual(s["narrativa"]["modalidad"], "entrega_realizada")
        self.assertEqual(s["encuadre"], "detalle_objeto_con_actores")
    def test_negativa_distinta(self):
        s = d.analizar_beat("Boabdil se negó a entregar Granada",
            [{"nombre":"Boabdil","tipo":"personaje"}])
        self.assertEqual(s["narrativa"]["modalidad"], "negativa")
        self.assertEqual(s["encuadre"], "primer_plano_tension")
        self.assertIn("negativa_entrega", s["que_sucede"])
        self.assertNotIn("entrega", s["que_sucede"])
    def test_exigencia_distinta(self):
        s = d.analizar_beat("Fernando exigió que Boabdil entregara Granada",
            [{"nombre":"Fernando","tipo":"personaje"},
             {"nombre":"Boabdil","tipo":"personaje"}])
        self.assertEqual(s["narrativa"]["modalidad"], "exigencia")
        self.assertEqual(s["narrativa"]["agente"], "Fernando")
        self.assertEqual(s["narrativa"]["paciente"], "Boabdil")
        self.assertEqual(s["encuadre"], "plano_medio_tension_dos_actores")
    def test_tres_decisiones_distintas(self):
        enc = {d.analizar_beat(v)["encuadre"] for v in (
            "Boabdil entregó las llaves de Granada",
            "Boabdil se negó a entregar Granada",
            "Fernando exigió que Boabdil entregara Granada")}
        self.assertEqual(len(enc), 3, enc)
    def test_causa_consecuencia(self):
        s = d.analizar_beat("La ciudad cayó porque no quedaba trigo, "
                            "por eso Boabdil partió al exilio")
        self.assertTrue(s["narrativa"]["causa"])
        self.assertTrue(s["narrativa"]["consecuencia"])

class TestEncuadreRender(unittest.TestCase):
    def plan(self, enc):
        return {"escenas": [{"escena": 0, "direccion": {"encuadre": enc}}]}
    def test_parametros_distintos(self):
        pp = r.parametros_encuadre(self.plan("primer_plano"), 0)[1]
        pg = r.parametros_encuadre(self.plan("plano_general_accion"), 0)[1]
        det = r.parametros_encuadre(self.plan("detalle_objeto_con_actores"), 0)[1]
        self.assertGreater(pp["escala"], pg["escala"])
        self.assertLess(pp["crop_top"], 1.0)
        self.assertLess(det["dx"], 0)
    def test_qa_plan_llega_ok(self):
        plan = {"escenas": [{"escena": 0, "direccion": {"encuadre": "primer_plano"}}]}
        trace = [{"escena": 0, "encuadre_plan": "primer_plano",
                  "composicion": {"protagonista_alto_px": 1500,
                                  "objeto_alto_px": 0}}]
        self.assertTrue(qa.qa_plan_llega_mp4(plan, trace)["ok"])
    def test_qa_bloquea_plan_no_llega(self):
        plan = {"escenas": [{"escena": 0, "direccion": {"encuadre": "primer_plano"}}]}
        trace = [{"escena": 0, "encuadre_plan": "busto_o_medio",
                  "composicion": {"protagonista_alto_px": 900,
                                  "objeto_alto_px": 0}}]
        rqa = qa.qa_plan_llega_mp4(plan, trace)
        self.assertFalse(rqa["ok"]); self.assertEqual(rqa["veredicto"], "BLOQUEADO")
    def test_qa_bloquea_sin_trazabilidad(self):
        plan = {"escenas": [{"escena": 0, "direccion": {"encuadre": "primer_plano"}}]}
        self.assertFalse(qa.qa_plan_llega_mp4(plan, [])["ok"])
    def test_evaluacion_api_sin_conectar(self):
        self.assertIn("no conectar", d.EVALUACION_MODELO_API["decision"])
        self.assertIn("0", d.EVALUACION_MODELO_API["costo_estimado"])

if __name__ == "__main__":
    unittest.main()
