#!/usr/bin/env python3
"""M1-M12: seleccion por acontecimiento, no activacion, ejecucion en
parametros que render consume, v03, rostros/encimes/motivacion."""
import unittest
import movimientos as mv
import director_visual

LL = lambda *ts: [{"nombre": t, "tipo": t} for t in ts]

class TestSeleccion(unittest.TestCase):
    def ids(self, *a, **k):
        return {m["id"] for m in mv.seleccionar(*a, **k)}

    def test_m1_m12_solo_hook(self):
        self.assertTrue({"M1", "M12"} <= self.ids(0, 7, "hereda", LL("personaje", "lugar")))
        self.assertFalse({"M1", "M12"} & self.ids(3, 7, "resiste", LL("personaje")))

    def test_m2_m6_m7_segun_capas(self):
        ids = self.ids(2, 7, "entra rival", LL("personaje", "personaje", "lugar"))
        self.assertTrue({"M2", "M6", "M7"} <= ids)
        solo = self.ids(2, 7, "sola", LL("personaje"))
        self.assertFalse({"M2", "M6", "M7"} & solo)

    def test_m3_m11_siempre_v03(self):
        for i in range(7):
            ids = self.ids(i, 7, "voz", LL("personaje"))
            self.assertTrue({"M3", "M11"} <= ids)
        m11 = [m for m in mv.seleccionar(0, 7, "x", LL("personaje"))
               if m["id"] == "M11"][0]
        self.assertFalse(m11["params"]["borde_blanco"])  # v9 no reactiva

    def test_m4_ritmo_tras_hook(self):
        self.assertNotIn("M4", self.ids(0, 7, "hook", LL("personaje")))
        self.assertIn("M4", self.ids(1, 7, "beat", LL("personaje")))

    def test_m5_solo_objeto_nombrado(self):
        self.assertIn("M5", self.ids(1, 7, "escudo", LL("personaje", "objeto")))
        self.assertNotIn("M5", self.ids(1, 7, "sin objeto", LL("personaje")))

    def test_m8_transicion_limitada(self):
        sel = [mv.seleccionar(i, 7, "voz", LL("personaje")) for i in range(7)]
        self.assertLessEqual(sum("M8" in {m["id"] for m in s} for s in sel), 2)

    def test_m9_solo_guerra(self):
        self.assertIn("M9", self.ids(2, 7, "batalla y asedio", LL("personaje")))
        self.assertNotIn("M9", self.ids(2, 7, "hereda en paz", LL("personaje")))

    def test_m10_solo_cierre_binaria(self):
        self.assertIn("M10", self.ids(6, 7, "¿Debil o reina? Comenta tu bando",
                                      LL("personaje")))
        self.assertNotIn("M10", self.ids(6, 7, "muere en 1126", LL("personaje")))
        self.assertNotIn("M10", self.ids(3, 7, "¿pregunta? comenta", LL("personaje")))

    def test_motivacion_obligatoria(self):
        for i in range(7):
            sel = mv.seleccionar(i, 7, "batalla escudo", LL("personaje", "personaje", "lugar", "objeto"))
            self.assertEqual(mv.validar_seleccion(sel), [])
            self.assertTrue(all(m["motivo"] for m in sel))
        malo = [{"id": "M4", "nombre": "x", "params": {}, "motivo": ""}]
        self.assertTrue(mv.validar_seleccion(malo))

class TestEjecucion(unittest.TestCase):
    def test_parametros_cada_movimiento(self):
        sel = mv.seleccionar(0, 7, "batalla", LL("personaje", "personaje", "lugar", "objeto"))
        p0 = mv.parametros_frame(sel, 0.0, 6.0, 0)
        p1 = mv.parametros_frame(sel, 3.0, 6.0, 0)
        self.assertIn("hook_spring", p0)                    # M1
        self.assertEqual(set(p1["parallax_px"]),            # M2
                         {"fondo", "gloria", "personaje", "objeto"})
        self.assertGreater(p1["parallax_px"]["personaje"],
                           p1["parallax_px"]["fondo"])
        self.assertGreater(p1["camara_zoom"], 1.0)          # M3
        self.assertLessEqual(p1["camara_zoom"], 1.07)
        self.assertIn("pulso_objeto", p0)                   # M5
        self.assertIn("desplazamiento_px", p1)              # M6
        self.assertGreaterEqual(p1["gloria_ancho_min_px"], 821)  # M7
        self.assertIn("atmosfera", p1)                      # M9
        self.assertTrue(p1["recorte_limpio_gate"])          # M11
        self.assertIn("rehook", p1)                         # M12
        sel4 = mv.seleccionar(1, 7, "beat", LL("personaje"))
        self.assertGreater(mv.parametros_frame(sel4, 0.35, 6)["punch"], 1.1)  # M4
        sel8 = mv.seleccionar(1, 7, "acto", LL("personaje"))
        self.assertGreater(mv.parametros_frame(sel8, 0.0, 6)["whip_zoom"], 1.1)  # M8
        sel10 = mv.seleccionar(6, 7, "¿a o b? comenta", LL("personaje"))
        self.assertTrue(mv.parametros_frame(sel10, 1, 6)["cierre_binaria"])  # M10

    def test_render_consume_no_solo_registra(self):
        import pathlib
        src = pathlib.Path(__file__).with_name("render.py").read_text()
        for token in ("parametros_frame", "camara_zoom", "parallax_px",
                      "whip_zoom", "atmosfera", "pulso_objeto", "punch",
                      "rehook", "qa_ejecucion", '"movimientos": mov'):
            self.assertIn(token, src)

    def test_director_plan_incluye_movimientos(self):
        guion = ('[0.0] VOZ: "Urraca hereda Leon"\n'
                 '  LLAMA personaje:Urraca zona=centro entra=crece\n'
                 '  LLAMA lugar:Leon zona=derecha entra=castillo-gloria\n'
                 '  LLAMA titulo:"URRACA 1109" zona=arriba entra=estampa\n'
                 '[6.0] VOZ: "¿Debil o reina? Comenta tu bando"\n'
                 '  LLAMA personaje:Urraca zona=centro entra=crece\n'
                 '  LLAMA titulo:"CIERRE" zona=arriba entra=estampa\n')
        plan = director_visual.plan(guion, {"resources": {}})
        ids0 = {m["id"] for m in plan["escenas"][0]["movimientos"]}
        ids1 = {m["id"] for m in plan["escenas"][1]["movimientos"]}
        self.assertTrue({"M1", "M2", "M7", "M12"} <= ids0)
        self.assertIn("M10", ids1)

class TestQA(unittest.TestCase):
    PLAN = {"escenas": [{"escena": 0, "movimientos": [{"id": "M1"}, {"id": "M3"}]}]}
    def frame(self, caja, ids=("M1", "M3")):
        return {"t": 0.0, "escena": 0, "movimientos": {"ids": list(ids)},
                "personajes": [{"nombre": "U", "caja": caja}]}

    def test_qa_ok(self):
        qa = mv.qa_ejecucion(self.PLAN, [self.frame(
            {"x": 200, "y": 400, "ancho": 600, "alto": 1200})])
        self.assertTrue(qa["ok"], qa)

    def test_qa_no_ejecutado_bloquea(self):
        qa = mv.qa_ejecucion(self.PLAN, [self.frame(
            {"x": 200, "y": 400, "ancho": 600, "alto": 1200}, ids=("M1",))])
        self.assertFalse(qa["ok"])

    def test_qa_rostro_cortado_bloquea(self):
        qa = mv.qa_ejecucion(self.PLAN, [self.frame(
            {"x": -300, "y": 400, "ancho": 900, "alto": 1200})])
        self.assertFalse(qa["ok"])

    def test_qa_encime_bloquea(self):
        f = self.frame({"x": 100, "y": 400, "ancho": 600, "alto": 1200})
        f["personajes"].append({"nombre": "R", "caja":
            {"x": 150, "y": 420, "ancho": 600, "alto": 1200}})
        self.assertFalse(mv.qa_ejecucion(self.PLAN, [f])["ok"])

if __name__ == "__main__":
    unittest.main()

class TestDetalleObra(unittest.TestCase):
    def test_detalle_objeto_declarado_no_es_repeticion(self):
        import repeticion
        inv = {"resources": {
            "Urraca": {"nombre": "Urraca", "tipo": "personaje",
                       "source_url": "obra1", "escenas": [0]},
            "Escudo": {"nombre": "Escudo", "tipo": "objeto",
                       "source_url": "obra1", "detalle_de_obra": True}}}
        self.assertEqual(repeticion.errores_repeticion(inv), [])
        inv["resources"]["Escudo"].pop("detalle_de_obra")
        self.assertTrue(repeticion.errores_repeticion(inv))

class TestDosPersonajes(unittest.TestCase):
    def test_qa_dos_personajes_55_60(self):
        import qa_visual
        actores = [{"nombre": "U", "caja": {"x": 0, "y": 700, "ancho": 560, "alto": 1100}},
                   {"nombre": "R", "caja": {"x": 560, "y": 730, "ancho": 520, "alto": 1070}}]
        r = qa_visual.evaluar_escena(actores)
        self.assertGreaterEqual(r["nota"], 90, r)
        actores[0]["caja"]["alto"] = 940  # 49% defecto Urraca
        self.assertLess(qa_visual.evaluar_escena(actores)["nota"], 85)
