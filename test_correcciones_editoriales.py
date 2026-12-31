"""Regresion correcciones editoriales: Boabdil integral 85 / Urraca 74.

Bypass preparador, inventario manual COMPLETE, mismo busto, Aixa
fantasma, Fernando chico, mascara oval gloria, fondos retrato, zoom
cara cortada, escudo tarjeta, Gelmirez domina, disparadores sin
LLAMA y QA geometrico 100 que no veia el frame."""
import hashlib, json, pathlib, tempfile, unittest
from PIL import Image, ImageDraw
import director_visual, preparador, qa_postrender, render, repeticion, urraca
from test_oleo_estricto import contrato


class IdentidadEstrictaTests(unittest.TestCase):
    def test_sin_regla_no_pasa_todo(self):
        self.assertFalse(preparador.identidad_ok(
            "recurso-inventado", "Medieval portrait painting"))
        self.assertTrue(preparador.identidad_ok(
            "recurso-inventado", "Recurso Inventado, oleo"))
        self.assertFalse(preparador.identidad_ok("escudo", "Medieval portrait"))
        self.assertTrue(preparador.identidad_ok("escudo", "Medieval shield"))

    def test_reglas_nuevas(self):
        casos = [("aixa", "Aixa, mother of Boabdil", "Portrait of a lady"),
                 ("gelmirez", "Diego Gelmirez", "Bishop portrait"),
                 ("santiago", "Santiago de Compostela cathedral",
                  "Santiago de Chile"),
                 ("lucena", "Lucena castle", "Andalusian castle"),
                 ("ronda", "Ronda, Spain", "Mountain town"),
                 ("malaga", "Malaga alcazaba", "Coastal fortress"),
                 ("zagal", "El Zagal, Muhammad XIII", "Moorish king"),
                 ("batallador", "Alfonso the Battler", "Alfonso portrait")]
        for rid, bueno, malo in casos:
            self.assertTrue(preparador.identidad_ok(rid, bueno), rid)
            self.assertFalse(preparador.identidad_ok(rid, malo), rid)


class EvidenciaBusquedaTests(unittest.TestCase):
    def test_inventario_manual_complete_bloquea(self):
        inv = {"status": "COMPLETE", "resources": {
            "boabdil": {"nombre": "Boabdil", "asset": "b.png"}}}
        self.assertTrue(preparador.validar_evidencia_busqueda(inv))

    def test_con_evidencia_pasa_y_fallback_declarado_pasa(self):
        inv = {"resources": {"boabdil": {
            "nombre": "Boabdil",
            "busqueda": {"evidencia": [{
                "proveedor": "Met", "ronda": 1, "consulta": "Boabdil",
                "resultado": "ok", "error": None},
               {"proveedor": "Met", "ronda": 2, "consulta": "Boabdil museum",
                "resultado": "ok", "error": None}]}}}}
        self.assertEqual(preparador.validar_evidencia_busqueda(inv), [])
        inv2 = {"resources": {"aixa": {
            "nombre": "Aixa", "estilo": "flow_declarado",
            "generation_declared": True}}}
        self.assertEqual(preparador.validar_evidencia_busqueda(inv2), [])

    def test_evidencia_incompleta_bloquea(self):
        inv = {"resources": {"x": {"nombre": "X", "busqueda": {
            "evidencia": [{"proveedor": "Met"}]}}}}
        self.assertTrue(preparador.validar_evidencia_busqueda(inv))

    def test_search_registra_evidencia_por_proveedor(self):
        class Prov:
            name = "Museo prueba"
            def search(self, query, limit):
                raise RuntimeError("sin red en prueba")
        with tempfile.TemporaryDirectory() as td:
            guion = pathlib.Path(td) / "g.guion"
            guion.write_text('[0.0] VOZ: "Aixa mira Granada."\n'
                             'LLAMA personaje:Aixa zona=centro entra=crece\n',
                             encoding="utf-8")
            manifest = preparador.search_candidates(
                guion, pathlib.Path(td) / "out", providers=[Prov()],
                rounds=2)
            ev = manifest["recursos"]["aixa"]["evidencia_busqueda"]
            llamadas = [e for e in ev if e["proveedor"] == "Museo prueba"]
            self.assertEqual([e["ronda"] for e in llamadas], [1, 2])
            self.assertTrue(all(e["consulta"] and e["resultado"] == "error"
                                and e["error"] for e in llamadas))
            self.assertEqual(
                preparador.validar_evidencia_busqueda(manifest), [])


GUION_SIN_LLAMA = """[0.0] VOZ: "El Zagal cae en Ronda y Malaga paga tributo."
LLAMA personaje:Boabdil zona=centro entra=crece
[5.0] VOZ: "El Batallador cruza Candespina y Viadangos a caballo por el lodo."
LLAMA personaje:Urraca zona=centro entra=crece
[10.0] VOZ: "Castilla y Galicia miran a Leon, espada escudo corona trono bandera castillo batalla y llaves."
LLAMA personaje:Urraca zona=centro entra=crece
"""


class SinLlamaTests(unittest.TestCase):
    def test_detecta_disparadores_sin_llama(self):
        ents = {e["entidad"] for e in
                director_visual.entidades_sin_llama(GUION_SIN_LLAMA)}
        self.assertTrue({"zagal", "ronda", "malaga", "tributo",
                         "batallador", "candespina", "viadangos",
                         "caballo", "lodo", "castilla", "galicia",
                         "leon", "espada", "escudo", "corona", "trono",
                         "bandera", "castillo", "batalla", "llaves"} <= ents)

    def test_llama_cubre_y_plan_bloquea(self):
        guion = ('[0.0] VOZ: "El Zagal entra en Ronda."\n'
                 'LLAMA personaje:Zagal zona=derecha entra=avanza\n'
                 'LLAMA lugar:Ronda zona=izquierda entra=castillo-gloria\n')
        self.assertEqual(director_visual.entidades_sin_llama(guion), [])
        p = director_visual.plan(GUION_SIN_LLAMA, {"resources": {}})
        self.assertTrue(p["errores"])
        self.assertEqual(p["errores"], p["bloqueos"])
        self.assertTrue(p["escenas"][0]["entidades_sin_llama"])


def _inv_gate(recurso, nombre="Boabdil"):
    return {"resources": {"r": {"nombre": nombre, **recurso}}}


class RenderGateTests(unittest.TestCase):
    def test_gloria_jpg_sin_silueta_bloquea(self):
        inv = _inv_gate({"tipo": "lugar", "estilo": "oleo_museo",
                         "asset": "alhambra.jpg",
                         "visual_contract": contrato()}, "Alhambra")
        self.assertTrue(any("gloria" in e and "ovalada" in e
                            for e in render.gate_inventario(inv)))

    def test_fondo_retrato_personaje_bloquea(self):
        inv = _inv_gate({"tipo": "personaje", "estilo": "oleo_museo",
                         "asset": "boabdil.png",
                         "visual_contract": contrato()})
        inv["fondos_por_escena"] = {"0": {
            "path": "boabdil.png", "estilo": "flow_declarado",
            "qa_visual": 9, "escenario_vacio": True,
            "sin_personajes": True,
            "visual_contract": contrato(
                source_kind="google_flow_oil", provider="Google Flow",
                prompt_sha256="x", generation_declared=True,
                escenario_vacio=True, sin_personajes=True)}}
        self.assertTrue(any("retrato" in e
                            for e in render.gate_inventario(inv)))

    def test_protagonista_3_escenas_sin_variantes_bloquea(self):
        base = {"tipo": "personaje", "rol": "protagonista",
                "estilo": "oleo_museo", "asset": "boabdil.png",
                "escenas": [{"indice": i} for i in range(3)],
                "visual_contract": contrato()}
        self.assertTrue(any("sin variantes" in e for e in
                            render.gate_inventario(_inv_gate(base))))
        con_var = {**base, "variantes_por_escena": {
            "0": "b1.png", "1": "b2.png", "2": "b3.png"},
            "variantes_visual_contract": {
                r: contrato() for r in ("b1.png", "b2.png", "b3.png")}}
        self.assertFalse(any("sin variantes" in e for e in
                             render.gate_inventario(_inv_gate(con_var))))

    def test_clamp_primer_plano_cara_con_margen(self):
        ancho, alto, cx = render.clamp_primer_plano(1600, 1400, 100)
        self.assertLessEqual(ancho, 1080)
        self.assertGreaterEqual(cx - ancho / 2, 40)
        self.assertLessEqual(cx + ancho / 2, 1040)
        pp = render.parametros_encuadre(
            {"escenas": [{"direccion": {"encuadre": "primer_plano"}}]}, 0)[1]
        self.assertLessEqual(pp["ancho_max_px"], 1080)
        self.assertGreater(pp["margen_cara_px"], 0)

    def test_escudo_alto_max_480_salvo_detalle(self):
        self.assertLessEqual(render.alto_objeto("Escudo", {}), 480)
        self.assertEqual(render.alto_objeto_render(
            "Escudo", {"alto": 760}, "busto_o_medio"), 480)
        self.assertGreater(render.alto_objeto_render(
            "Escudo", {"alto": 760, "detalle": True},
            "detalle_objeto"), 480)
        inv = _inv_gate({"tipo": "objeto", "estilo": "oleo_museo",
                         "asset": "escudo.png",
                         "objeto_render": {"alto": 760},
                         "visual_contract": contrato()}, "Escudo")
        self.assertTrue(any("escudo alto" in e
                            for e in render.gate_inventario(inv)))


class QaPostrenderTests(unittest.TestCase):
    TRACE = [{"t": 1.0, "escena": 0,
              "personajes": [{"nombre": "Gelmirez",
                              "caja": {"x": 300, "y": 500, "ancho": 480,
                                       "alto": 1200, "clase": "busto"}}],
              "objetos": [{"nombre": "Escudo",
                           "caja": {"x": 380, "y": 900, "ancho": 320,
                                    "alto": 400}}],
              "gloria": [], "fondo": "gelmirez.png",
              "titulo": {"texto": "1109", "caja": {
                  "x": 10, "y": 500, "ancho": 400, "alto": 100}}}]

    def test_objeto_sobre_cuerpo(self):
        r = qa_postrender.detectar_objetos_sobre_cuerpos(self.TRACE)
        self.assertFalse(r["ok"])
        self.assertGreater(r["invasiones"][0]["ratio_sobre_cuerpo"], 0.35)
        limpio = [dict(self.TRACE[0], objetos=[{
            "nombre": "Escudo",
            "caja": {"x": 850, "y": 900, "ancho": 200, "alto": 300}}])]
        self.assertTrue(qa_postrender.detectar_objetos_sobre_cuerpos(
            limpio)["ok"])

    def test_duplicados_y_protagonista_en_fondo(self):
        trace = [dict(self.TRACE[0], personajes=[
            self.TRACE[0]["personajes"][0],
            dict(self.TRACE[0]["personajes"][0])])]
        inv = {"resources": {"g": {"nombre": "Gelmirez",
                                   "tipo": "personaje",
                                   "asset": "gelmirez.png"}}}
        r = qa_postrender.detectar_duplicados(trace, inv)
        tipos = {d["tipo"] for d in r["duplicados"]}
        self.assertIn("nombre_duplicado", tipos)
        self.assertIn("protagonista_en_fondo", tipos)

    def test_titulo_zona_segura(self):
        r = qa_postrender.validar_titulo_zona_segura(
            self.TRACE[0]["titulo"], self.TRACE[0]["personajes"])
        self.assertFalse(r["ok"])
        bueno = {"caja": {"x": 340, "y": 78, "ancho": 400, "alto": 110}}
        self.assertTrue(qa_postrender.validar_titulo_zona_segura(
            bueno, self.TRACE[0]["personajes"])["ok"])
        self.assertFalse(qa_postrender.detectar_titulos_fuera_zona_segura(
            self.TRACE)["ok"])


class RecorteEstrictoTests(unittest.TestCase):
    def _png(self, size, dibujo):
        d = tempfile.mkdtemp(); p = pathlib.Path(d) / "r.png"
        im = Image.new("RGBA", size, (0, 0, 0, 0))
        dibujo(ImageDraw.Draw(im)); im.save(p); return p

    def test_personaje_relleno_mas_75_rechaza(self):
        ovalo = self._png((600, 1000), lambda d: d.ellipse(
            (150, 50, 450, 950), fill=(90, 60, 40, 255)))
        self.assertFalse(urraca.recorte_impecable(
            ovalo, tipo="personaje")["impecable"])

    def test_borde_recto_y_cortado_rechaza(self):
        recto = self._png((600, 1000), lambda d: d.rectangle(
            (100, 100, 500, 900), fill=(90, 60, 40, 255)))
        r = urraca.recorte_impecable(recto)
        self.assertFalse(r["impecable"])
        self.assertTrue(any("borde recto" in e for e in r["errores"]))
        cortado = self._png((600, 1000), lambda d: d.ellipse(
            (-200, 0, 400, 900), fill=(90, 60, 40, 255)))
        r2 = urraca.recorte_impecable(cortado)
        self.assertFalse(r2["impecable"])
        self.assertTrue(any("cortado" in e for e in r2["errores"]))

    def test_fantasma_semi_mas_18_rechaza(self):
        fantasma = self._png((600, 1000), lambda d: (
            d.ellipse((150, 50, 450, 950), fill=(90, 60, 40, 255)),
            d.rectangle((0, 0, 600, 1000), fill=(200, 200, 200, 60))))
        # rectangulo semi sobre todo: masa semitransparente dominante
        self.assertFalse(urraca.recorte_impecable(fantasma)["impecable"])


class RepeticionObraTests(unittest.TestCase):
    def test_misma_obra_escenas_y_retrato_base(self):
        inv = {"resources": {"boabdil": {
            "nombre": "Boabdil", "tipo": "personaje", "asset": "b.png",
            "source_url": "https://example.org/obra-boabdil",
            "escenas": [{"indice": 0}, {"indice": 1}],
            "variantes_por_escena": {"0": "b1.png", "1": "b2.png"},
            "variantes_source_url": {
                "0": "https://example.org/obra-boabdil",
                "1": "https://example.org/obra-boabdil"}}}}
        errores = repeticion.errores_repeticion(inv)
        self.assertTrue(any("misma obra fuente en escenas" in e
                            for e in errores), errores)
        inv2 = {"resources": {"urraca": {
            "nombre": "Urraca", "tipo": "personaje", "asset": "u.png",
            "escenas": [{"indice": i} for i in range(3)]}}}
        self.assertTrue(any("retrato base repetido" in e for e in
                            repeticion.errores_repeticion(inv2)))

    def test_misma_obra_dos_recursos_y_fondos(self):
        inv = {"resources": {
                   "a": {"nombre": "A", "source_url": "https://x/obra"},
                   "b": {"nombre": "B", "source_url": "https://x/obra"}},
               "fondos_por_escena": {
                   "0": {"path": "f1.jpg", "source_url": "https://x/fondo"},
                   "1": {"path": "f2.jpg", "source_url": "https://x/fondo"}}}
        errores = repeticion.errores_repeticion(inv)
        self.assertTrue(any("misma obra fuente para" in e for e in errores))
        self.assertTrue(any("fondo misma obra" in e for e in errores))


if __name__ == "__main__":
    unittest.main()
