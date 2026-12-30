import unittest
import sincronizador

GUION = """[00.0] VOZ: "Isabel la Católica y Fernando avanzan. Isabel mira Granada."
  LLAMA personaje:Isabel zona=derecha entra=avanza
  LLAMA personaje:Fernando zona=derecha entra=avanza
[05.0] VOZ: "Isabel entrega las llaves de la Alhambra."
  LLAMA personaje:Isabel zona=derecha entra=avanza
  LLAMA objeto:Escudo zona=derecha entra=estampa
"""
INV = {"resources": {n.lower(): {"nombre": n, "tipo": t, "asset": f"{n}.png"}
       for n, t in [("Isabel", "personaje"), ("Fernando", "personaje"),
                    ("Escudo", "objeto")]}}
PALABRAS = [{"palabra": w, "inicio": i * 0.5, "fin": i * 0.5 + 0.4}
            for i, w in enumerate(
                "Isabel la Católica y Fernando avanzan Isabel mira Granada "
                "Isabel entrega las llaves de la Alhambra".split())]


class SincronizadorTests(unittest.TestCase):
    def test_multipalabra_acentos_y_repeticiones(self):
        reg = sincronizador.registro(GUION, INV, PALABRAS, 12.0)
        self.assertEqual(reg["errores"], [])
        self.assertEqual(reg["estado"], "SINCRONIZADO")
        isabel = [a for a in reg["apariciones"] if a["entidad"] == "Isabel"]
        # nombre completo multipalabra con acento gana, inicio/fin exactos
        self.assertEqual(isabel[0]["alias_usado"], "isabel la catolica")
        self.assertEqual((isabel[0]["inicio_voz"], isabel[0]["fin_voz"]), (0.0, 1.4))
        # repeticiones en orden, cada una su mencion
        self.assertLess(isabel[0]["entrada_visual"], isabel[1]["entrada_visual"])
        escudo = [a for a in reg["apariciones"] if a["entidad"] == "Escudo"][0]
        self.assertEqual(escudo["alias_usado"], "llaves de la alhambra")

    def test_alias_ambiguo_detectado(self):
        inv = {"resources": {
            "a": {"nombre": "Felipe", "tipo": "personaje", "alias": ["rey"]},
            "b": {"nombre": "Carlos", "tipo": "personaje", "alias": ["rey"]}}}
        guion = ('[00.0] VOZ: "El rey manda."\n'
                 '  LLAMA personaje:Felipe zona=centro entra=crece\n'
                 '  LLAMA personaje:Carlos zona=derecha entra=avanza\n')
        reg = sincronizador.registro(guion, inv, PALABRAS, 12.0)
        self.assertTrue(any("alias ambiguo 'rey'" in e for e in reg["errores"]))

    def test_timestamps_invalidos_rechazados(self):
        malas = [{"palabra": "Isabel", "inicio": 3.0, "fin": 2.0},
                 {"palabra": "Fernando", "inicio": "x", "fin": 4.0}]
        reg = sincronizador.registro(GUION, INV, malas, 12.0)
        self.assertEqual(reg["estado"], "INCIERTO")
        self.assertTrue(any("timestamp" in e for e in reg["errores"]))
        self.assertTrue(all(a["entrada_visual"] is None
                            for a in reg["apariciones"]))

    def test_sin_whisper_incierto_sin_fabricar(self):
        reg = sincronizador.registro(GUION, INV, None, 12.0, voz=None)
        self.assertEqual(reg["estado"], "INCIERTO")
        self.assertTrue(reg["errores"])
        self.assertFalse(reg["estimado"])


if __name__ == "__main__":
    unittest.main()
