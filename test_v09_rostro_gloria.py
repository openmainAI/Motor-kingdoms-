"""Regresion v09: rostro libre frame a frame y gloria medida.

Defecto v08 NO aprobado: escudo/espada invadian caja facial en
frames reales (recolocar solo lateral fallaba y dibujaba igual),
QA no inspeccionaba rostro y gloria 1020px era declarado, no medido.
"""
import unittest
from PIL import Image
import qa_postrender, render


def _frame(t, escena, objeto_caja, personaje_caja=None):
    personaje_caja = personaje_caja or {"x": 200, "y": 600, "ancho": 600, "alto": 1200}
    return {"t": t, "escena": escena,
            "personajes": [{"nombre": "Boabdil", "caja": personaje_caja,
                            "rostro": qa_postrender.caja_rostro(personaje_caja)}],
            "objetos": [{"nombre": "Escudo", "caja": objeto_caja}],
            "gloria": []}


class RostroTemporalTests(unittest.TestCase):
    def test_objeto_sobre_rostro_bloquea(self):
        # objeto centrado sobre ojos/nariz/boca
        trace = [_frame(19.5, 3, {"x": 400, "y": 700, "ancho": 280, "alto": 540})]
        r = qa_postrender.inspeccion_temporal_rostro(trace)
        self.assertFalse(r["ok"])
        self.assertEqual(r["total_invasiones"], 1)
        self.assertEqual(r["invasiones"][0]["objeto"], "Escudo")

    def test_inspeccion_temporal_detecta_invasion_transitoria(self):
        # 29 frames limpios y 1 solo frame invadiendo: el frame
        # muestra de QA clasico lo perderia; la inspeccion densa no.
        limpio = {"x": 800, "y": 1250, "ancho": 260, "alto": 500}
        trace = [_frame(19.42 + i / 30, 3, dict(limpio)) for i in range(30)]
        trace[17]["objetos"][0]["caja"] = {"x": 620, "y": 760,
                                           "ancho": 280, "alto": 540}
        r = qa_postrender.inspeccion_temporal_rostro(trace)
        self.assertFalse(r["ok"])
        self.assertEqual(r["frames_inspeccionados"], 30)
        self.assertEqual(r["total_invasiones"], 1)
        self.assertAlmostEqual(r["invasiones"][0]["t"], 19.42 + 17 / 30)

    def test_recolocar_baja_objeto_bajo_rostro(self):
        # caso v08 escudo: lateral no cabe, bajar bajo rostro si
        personaje = {"x": 180, "y": 640, "ancho": 720, "alto": 1344}
        objeto = {"x": 700, "y": 890, "ancho": 273, "alto": 540}
        self.assertTrue(render._intersecta(objeto, render.caja_rostro(personaje)))
        caja, recolocado, invade = render.recolocar_objeto_fuera_rostro(
            objeto, [personaje])
        self.assertTrue(recolocado)
        self.assertFalse(invade)
        self.assertFalse(render._intersecta(caja, render.caja_rostro(personaje)))
        self.assertGreaterEqual(caja["x"], 0)
        self.assertLessEqual(caja["x"] + caja["ancho"], render.W)
        self.assertLessEqual(caja["y"] + caja["alto"], render.H)


class GloriaMedidaTests(unittest.TestCase):
    def test_gloria_medida_descuenta_margenes_transparentes(self):
        # asset declarado 1020 de ancho pero solo 700px con alfa:
        # la medicion sobre pixeles debe dar 700, no 1020
        im = Image.new("RGBA", (1020, 300), (0, 0, 0, 0))
        for x in range(160, 860):
            for y in range(40, 260):
                im.putpixel((x, y), (180, 120, 60, 255))
        m = qa_postrender.medir_ancho_visible_alpha(im, 30, 500)
        self.assertEqual(m["ancho_visible_px"], 700)
        self.assertEqual(m["caja_visible"]["x"], 190)

    def test_gloria_medida_recorta_al_lienzo(self):
        im = Image.new("RGBA", (1020, 300), (180, 120, 60, 255))
        m = qa_postrender.medir_ancho_visible_alpha(im, 200, 500)
        self.assertEqual(m["ancho_visible_px"], 880)  # 1080-200

    def test_gloria_por_escena_px_y_pct(self):
        trace = [{"t": 1.0, "escena": 0, "personajes": [], "objetos": [],
                  "gloria": [{"nombre": "Granada", "ancho_visible_px": 918}]},
                 {"t": 2.0, "escena": 0, "personajes": [], "objetos": [],
                  "gloria": [{"nombre": "Granada", "ancho_visible_px": 1015}]},
                 {"t": 12.0, "escena": 2, "personajes": [], "objetos": [],
                  "gloria": [{"nombre": "Alhambra", "ancho_visible_px": 990}]}]
        r = qa_postrender.medir_gloria_trazabilidad(trace)
        self.assertEqual(r[0]["ancho_visible_max_px"], 1015)
        self.assertEqual(r[0]["ocupacion_max_pct"], 94.0)
        self.assertEqual(r[2]["ancho_visible_max_px"], 990)
        self.assertGreaterEqual(r[2]["ancho_visible_max_px"], 821)


if __name__ == "__main__":
    unittest.main()
