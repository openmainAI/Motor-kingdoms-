import unittest
import director_visual as d
import qa_postrender as qa

GUION = """[0.0] VOZ: "Urraca hereda el trono de Leon y Castilla."
LLAMA personaje:Urraca zona=centro entra=crece
LLAMA lugar:Leon zona=izquierda entra=castillo-gloria
[5.0] VOZ: "Boabdil entrega las llaves de la Alhambra."
LLAMA personaje:Boabdil zona=centro entra=desplaza
LLAMA objeto:Escudo zona=derecha entra=estampa
[10.0] VOZ: "La caballeria carga y la batalla decide el reino."
LLAMA personaje:Boabdil zona=izquierda entra=avanza
[15.0] VOZ: "Pierde el territorio, la frontera se parte y el reino cae."
LLAMA personaje:Boabdil zona=centro entra=desplaza
[20.0] VOZ: "Muere encerrada, sola, sin corona ni pueblo."
LLAMA personaje:Juana zona=centro entra=crece
"""
INV = {"resources": {"Urraca": {"nombre": "Urraca", "origen": "oleo_museo"},
                     "Boabdil": {"nombre": "Boabdil", "origen": "oleo_museo"}}}

class TestSemantico(unittest.TestCase):
    def test_trono_detalle_no_cuerpo_impuesto(self):
        s = d.analizar_beat("Se sienta en el trono")
        self.assertEqual(s["encuadre"], "detalle_objeto")
        self.assertIn("no impuesto", s["cuerpo_completo"])
    def test_entrega_llaves_detalle(self):
        s = d.analizar_beat("Entrega las llaves de la ciudad")
        self.assertEqual(s["encuadre"], "detalle_objeto_con_actores")
        self.assertIn("entrega", s["que_sucede"])
    def test_batalla_caballeria_general(self):
        s = d.analizar_beat("La caballeria carga en la batalla")
        self.assertEqual(s["encuadre"], "plano_general_accion")
        self.assertIn("caballeria", s["entidades"]["animal"])
    def test_banderas_escudos_objetos(self):
        s = d.analizar_beat("Alzan banderas y escudos ante la muralla")
        self.assertTrue({"banderas","escudos"} <= set(
            e["entidad"] for e in s["elementos_necesarios"]) or
            s["entidades"].get("arquitectura"))
    def test_ciudad_arquitectura(self):
        s = d.analizar_beat("La ciudad cercada, sus torres y murallas resisten")
        self.assertIn("arquitectura", s["entidades"])
    def test_territorio_mapa_si(self):
        s = d.analizar_beat("Conquista el reino y expande el territorio")
        self.assertTrue(s["cartografia"]["usar"])
    def test_mapa_no_decorativo(self):
        s = d.analizar_beat("Boabdil mira la Alhambra al amanecer")
        self.assertFalse(s["cartografia"]["usar"])
    def test_muerte_encierro_primer_plano(self):
        s = d.analizar_beat("Muere encerrada en la torre")
        self.assertEqual(s["encuadre"], "primer_plano")
    def test_cambio_encuadre_por_beat(self):
        plan = d.plan(GUION, INV)
        enc = [e["direccion"]["encuadre"] for e in plan["escenas"]]
        self.assertGreaterEqual(len(set(enc)), 4, enc)
    def test_flow_si_falta_material(self):
        plan = d.plan(GUION, INV)
        estados = [r["estado"] for e in plan["escenas"] for r in e["recursos"]]
        self.assertIn("solicitar_flow_declarado", estados)
        prompts = [r for e in plan["escenas"] for r in e["recursos"]
                   if r["estado"] == "solicitar_flow_declarado"]
        self.assertTrue(all(r.get("prompt_flow_oleo") for r in prompts))
    def test_en_inventario_no_pide_flow(self):
        plan = d.plan(GUION, INV)
        urraca = [r for e in plan["escenas"] for r in e["recursos"]
                  if r["entidad"] == "Urraca"]
        self.assertEqual(urraca[0]["estado"], "en_inventario_oleo")
    def test_qa_semantico_oro(self):
        r = qa.qa_semantico(d.plan(GUION, INV), {"estado": "OK"})
        self.assertTrue(r["ok"], r)
    def test_qa_bloquea_mapa_falso(self):
        plan = d.plan(GUION, INV)
        plan["escenas"][0]["direccion"]["cartografia"] = {"usar": True}
        plan["escenas"][0]["semantica"]["cartografia"] = {"usar": False}
        self.assertFalse(qa.qa_semantico(plan)["ok"])
    def test_qa_bloquea_desync(self):
        r = qa.qa_semantico(d.plan(GUION, INV), {"estado": "INCIERTO"})
        self.assertEqual(r["veredicto"], "BLOQUEADO")
    def test_qa_bloquea_sin_recurso(self):
        plan = d.plan(GUION, INV)
        plan["escenas"][1]["recursos"][0]["estado"] = "generico"
        self.assertFalse(qa.qa_semantico(plan)["ok"])

if __name__ == "__main__":
    unittest.main()

class TestContratoModelo(unittest.TestCase):
    def test_desglose_valido(self):
        dsg = {"acontecimientos": [{"que_sucede": "entrega", "quien": ["Boabdil"],
               "donde": "Alhambra", "elementos_visuales": ["llaves"]}],
               "elementos_faltantes": ["llaves"]}
        self.assertTrue(d.validar_desglose_modelo(
            dsg, "Boabdil entrega las llaves")["ok"])
    def test_rechaza_inventado_y_orden(self):
        dsg = {"acontecimientos": [{"que_sucede": "x", "quien": ["Napoleon"],
               "donde": "y", "elementos_visuales": [], "orden_render": True}]}
        r = d.validar_desglose_modelo(dsg, "Boabdil entrega las llaves")
        self.assertFalse(r["ok"]); self.assertEqual(r["decision_muse"], "rechaza")
