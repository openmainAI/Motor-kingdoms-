import json, tempfile, unittest
from pathlib import Path
from PIL import Image
import io
import preparador
from preparador import Candidate

def png():
    b=io.BytesIO(); Image.new("RGB",(800,1000),(120,90,60)).save(b,"PNG"); return b.getvalue()

class Fake:
    name="FakeMuseum"
    def search(self,q,limit):
        return [
          Candidate("f:1",self.name,"Urraca of Leon portrait","https://x/1","https://x/1.png","Public Domain","","A","A","", "1109","image/png",800,1000,True),
          Candidate("f:2",self.name,"Prehispanic vessel","https://x/2","https://x/2.png","Public Domain","","A","A","","","image/png",800,1000,True),
          Candidate("f:3",self.name,"Urraca of Leon copy","https://x/3","https://x/3.png","All Rights Reserved","","A","A","","","image/png",800,1000,False),
        ]

GUION='[0.0] VOZ: "Urraca hereda Leon"\n  LLAMA personaje:Urraca zona=centro entra=crece\n  LLAMA objeto:Escudo zona=derecha entra=avanza\n'

class TestAdquisicion(unittest.TestCase):
    def test_busqueda_2_rondas_descartes_motivo(self):
        with tempfile.TemporaryDirectory() as td:
            g=Path(td)/"g.guion"; g.write_text(GUION)
            m=preparador.search_candidates(g,Path(td)/"out",providers=[Fake()],
                downloader=lambda u:(png(),"image/png"),rounds=2)
            self.assertEqual(m["rondas_ejecutadas"],2)
            u=m["recursos"]["urraca"]
            self.assertTrue(u["candidatos"])
            self.assertTrue(all(c["sha256"] and c["motivo_aceptacion"] for c in u["candidatos"]))
            motivos=" ".join(d["motivo_descarte"] for d in u["descartados"])
            self.assertIn("identidad",motivos); self.assertIn("licencia",motivos)
            self.assertTrue((Path(td)/"out"/"asset_candidates.json").exists())
            self.assertTrue(m["proveedores_no_disponibles"])
    def test_sin_2_rondas_no_complete(self):
        datos={"recursos":{"urraca":{"nombre":"Urraca","evidencia_busqueda":[
            {"proveedor":"Met","ronda":1,"consulta":"Urraca","resultado":"ok"}]}}}
        self.assertTrue(any("2 rondas" in e for e in preparador.validar_evidencia_busqueda(datos)))
    def test_identidad_alfonso_y_galicia(self):
        self.assertTrue(preparador.identidad_ok("alfonso-vi","Alfonso VI of Leon"))
        self.assertFalse(preparador.identidad_ok("alfonso-vi","Alfonso VII of Leon"))
        self.assertTrue(preparador.identidad_ok("galicia","Galicia Spain castle"))
        self.assertFalse(preparador.identidad_ok("urraca","Shield coat of arms"))

if __name__=="__main__": unittest.main()

class TestIdentidadContexto(unittest.TestCase):
    def test_rechazos_reales_urraca(self):
        self.assertFalse(preparador.identidad_ok("alfonso-vi","Portugal, koning Alfonso VI, twee vintems"))
        self.assertFalse(preparador.identidad_ok("escudo","Cup with saucer with a coat of arms"))
        self.assertFalse(preparador.identidad_ok("corona","Pendant of Horus wearing the double crown"))
        self.assertFalse(preparador.identidad_ok("santiago","Portret van Agustin Antolinez aartsbisschop van Santiago"))
