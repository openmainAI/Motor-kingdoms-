import json, pathlib, unittest
import director_visual, render, sincronizador

GUION = """[00.0] VOZ: "Boabdil hereda Granada y Fernando avanza."
  LLAMA personaje:Boabdil zona=centro entra=crece
  LLAMA lugar:Granada zona=izquierda entra=castillo-gloria
  LLAMA titulo:"BOABDIL" zona=arriba entra=estampa
[05.0] VOZ: "Fernando e Isabel avanzan, Boabdil entrega las llaves de la Alhambra."
  LLAMA personaje:Fernando zona=derecha entra=avanza
  LLAMA personaje:Isabel zona=derecha entra=avanza
  LLAMA objeto:Escudo zona=derecha entra=estampa
  LLAMA personaje:Boabdil zona=izquierda entra=desplaza
  LLAMA titulo:"1492" zona=arriba entra=estampa
"""
PALABRAS = [{"palabra": w, "inicio": i * 0.5, "fin": i * 0.5 + 0.4} for i, w in enumerate(
    "Boabdil hereda Granada y Fernando avanza Fernando e Isabel avanzan Boabdil entrega las llaves de la Alhambra".split())]
INV = {"resources": {n.lower(): {"nombre": n, "tipo": t, "asset": f"{n}.png"}
       for n, t in [("Boabdil", "personaje"), ("Granada", "lugar"),
                    ("Fernando", "personaje"), ("Isabel", "personaje"),
                    ("Escudo", "objeto")]}}


class DirectorTests(unittest.TestCase):
    def test_sincronizador_alias_y_repetidas(self):
        reg = sincronizador.registro(GUION, INV, PALABRAS, 12.0)
        self.assertEqual(reg["errores"], [])
        boabdil = [a for a in reg["apariciones"] if a["entidad"] == "Boabdil"]
        self.assertEqual([a["mencion_numero"] for a in boabdil], [1, 2])
        self.assertLess(boabdil[0]["entrada_visual"], boabdil[1]["entrada_visual"])
        escudo = [a for a in reg["apariciones"] if a["entidad"] == "Escudo"][0]
        self.assertEqual(escudo["alias_usado"], "llaves de la alhambra")
        self.assertEqual(escudo["confianza"], 0.95)

    def test_sincronizador_sin_whisper_incierto(self):
        reg = sincronizador.registro(GUION, INV, None, 12.0, voz=None)
        self.assertEqual(reg["estado"], "INCIERTO")
        self.assertTrue(reg["errores"])  # render bloquea
        self.assertTrue(all(a["entrada_visual"] is None
                            for a in reg["apariciones"]))  # sin fabricar tiempos

    def test_interpolador_continuidad(self):
        kfs = [{"t": 5.0, "x": 100, "y": 200, "escala": 1.0, "opacidad": 0.0, "easing": "ease-out"},
               {"t": 5.6, "x": 300, "y": 200, "escala": 1.0, "opacidad": 1.0, "easing": "ease-in-out"}]
        fin = render.interpolar_keyframes(kfs, 5.6)
        inicio_sig = render.interpolar_keyframes(kfs, 5.6)
        self.assertLess(abs(fin["x"] - inicio_sig["x"]), 1)
        medio = render.interpolar_keyframes(kfs, 5.3)
        self.assertTrue(100 < medio["x"] < 300)

    def test_director_plan(self):
        p = director_visual.plan(GUION, INV)
        self.assertEqual(len(p["escenas"]), 2)
        tipos = {c["tipo"] for e in p["escenas"] for c in e["complementarios"]}
        self.assertIn("heraldica", tipos)
        self.assertIn("objeto_primer_plano", tipos)
        self.assertLess(p["escenas"][1]["evolucion_protagonista"]["escala"], 1.05)

    def test_objeto_aparece_en_frame(self):
        base = pathlib.Path("producciones/boabdil-v04")
        if not (base / "inventory.json").exists():
            self.skipTest("sin produccion boabdil-v04")
        inv = json.loads((base / "inventory.json").read_text())
        if not any(r.get("tipo") == "objeto" for r in inv["resources"].values()):
            self.skipTest("sin objeto en inventario")
        import motor as motor_v6
        guion = (base / "guion.guion").read_text()
        timeline = motor_v6.motor(guion, motor_v6.cargar_registro(base / "inventory.json"),
                                  33.033, asset_root=base)
        self.assertTrue(timeline["ok"], timeline["errores"])
        sync = sincronizador.cargar_o_generar(base, guion, inv, 33.033,
                                              base / "voz-boabdil-v01-guille.mp3")
        r = render.Render(base, timeline, inv, sync, director_visual.plan(guion, inv))
        escudo = [a for a in sync["apariciones"] if a["entidad"] == "Escudo"][0]
        antes = r.frame(max(0, escudo["entrada_visual"] - 1.0))
        despues = r.frame(escudo["entrada_visual"] + 1.2)
        # zona objeto derecha primer plano: debe cambiar al entrar
        zona_a = antes.crop((600, 800, 1080, 1350))
        zona_d = despues.crop((600, 800, 1080, 1350))
        diff = sum(abs(x - y) for x, y in zip(zona_a.convert("L").getdata(),
                                              zona_d.convert("L").getdata())) / (480 * 550)
        self.assertGreater(diff, 1.0)


if __name__ == "__main__":
    unittest.main()
