import unittest, oleo_estricto
class FondoFlow(unittest.TestCase):
    def fondo(self, **kw):
        f={"path":"salon.jpg","estilo":"flow_declarado","qa_visual":9,"escenario_vacio":True,"sin_personajes":True,
           "visual_contract":{"source_kind":"google_flow_oil","escenario_vacio":True,"sin_personajes":True}}
        f.update(kw); return f
    def test_flow_vacio_pasa(self):
        self.assertEqual(oleo_estricto.validar_fondo("fondo escena 0", self.fondo()), [])
    def test_retrato_protagonista_rechaza(self):
        self.assertTrue(oleo_estricto.validar_fondo("fondo", self.fondo(estilo="oleo_museo", protagonista="Urraca")))
    def test_con_personajes_rechaza(self):
        self.assertTrue(any("sin_personajes" in e for e in oleo_estricto.validar_fondo("fondo", self.fondo(sin_personajes=False))))
    def test_prompt_sin_personajes(self):
        p=oleo_estricto.prompt_flow_fondo("gothic hall")
        self.assertIn("no people", p); self.assertIn("no characters", p)
if __name__=="__main__": unittest.main()
