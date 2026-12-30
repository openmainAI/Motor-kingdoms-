"""Regresion de la puerta tecnica con MP4 sinteticos reales (ffmpeg/ffprobe)."""
from __future__ import annotations
import pathlib, shutil, subprocess, tempfile, unittest
import qa_tecnico

FFMPEG, FFPROBE = shutil.which("ffmpeg"), shutil.which("ffprobe")

@unittest.skipUnless(FFMPEG and FFPROBE, "ffmpeg/ffprobe requeridos")
class QATecnicoMp4Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="kingdoms-qa-")
        cls.root = pathlib.Path(cls.temp.name)
    @classmethod
    def tearDownClass(cls): cls.temp.cleanup()

    def build(self, name, video_filter=None, *, audio=True, amplitude="0.25", duration=4.0, video="testsrc2"):
        target = self.root / f"{name}.mp4"
        source = (f"color=c=gray:s=320x180:r=24:d={duration}" if video == "solid-gray"
                  else f"testsrc2=size=320x180:rate=24:duration={duration}")
        cmd = [FFMPEG, "-hide_banner", "-loglevel", "error", "-y",
               "-f", "lavfi", "-i", source]
        if audio:
            cmd += ["-f", "lavfi", "-i", f"aevalsrc={amplitude}*sin(2*PI*440*t):s=48000:d={duration}"]
        if video_filter: cmd += ["-vf", video_filter]
        cmd += ["-map", "0:v:0"]
        if audio: cmd += ["-map", "1:a:0"]
        cmd += ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "22", "-pix_fmt", "yuv420p"]
        if audio: cmd += ["-c:a", "aac", "-b:a", "160k"]
        cmd += ["-shortest", str(target)]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        self.assertEqual(res.returncode, 0, res.stderr)
        return target

    def test_mp4_limpio_con_audio_pasa_y_reporta_metadata(self):
        report = qa_tecnico.evaluar_mp4(self.build("clean"))
        self.assertTrue(report["ok"], report["blockers"])
        self.assertEqual(report["veredicto"], "ORO")
        self.assertEqual((report["media"]["width_px"], report["media"]["height_px"]), (320, 180))
        self.assertGreater(report["media"]["fps"], 23)
        self.assertIsNotNone(report["audio"]["integrated_lufs"])
        self.assertIsNotNone(report["audio"]["true_peak_dbtp"])
        self.assertFalse(report["source_modified"])

    def test_negro_sostenido_bloquea(self):
        clip = self.build("black", "drawbox=x=0:y=0:w=iw:h=ih:color=black:t=fill:enable='between(t,1,1.8)'")
        report = qa_tecnico.evaluar_mp4(clip)
        self.assertFalse(report["ok"]); self.assertTrue(report["video"]["black_runs"])
        self.assertTrue(any("negros" in x for x in report["blockers"]))

    def test_escena_oscura_con_detalle_no_se_confunde_con_negro(self):
        report = qa_tecnico.evaluar_mp4(self.build("dark-scene", "eq=brightness=-0.45"))
        self.assertTrue(report["ok"], report["blockers"])
        self.assertFalse(report["video"]["black_runs"])

    def test_pausa_visual_breve_se_tolera(self):
        clip = self.build("brief-hold", "tpad=stop_mode=clone:stop_duration=0.5", audio=False)
        report = qa_tecnico.evaluar_mp4(clip)
        self.assertFalse(report["video"]["freeze_runs"])

    def test_negro_breve_de_transicion_se_tolera(self):
        clip = self.build("brief-black", "drawbox=x=0:y=0:w=iw:h=ih:color=black:t=fill:enable='between(t,1,1.20)'")
        report = qa_tecnico.evaluar_mp4(clip)
        self.assertFalse(report["video"]["black_runs"])

    def test_blanco_sostenido_bloquea(self):
        clip = self.build("white", "drawbox=x=0:y=0:w=iw:h=ih:color=white:t=fill:enable='between(t,1,1.8)'")
        report = qa_tecnico.evaluar_mp4(clip)
        self.assertFalse(report["ok"]); self.assertTrue(report["video"]["white_runs"])
        self.assertTrue(any("blancos" in x for x in report["blockers"]))

    def test_congelacion_prolongada_bloquea(self):
        clip = self.build("freeze", "tpad=stop_mode=clone:stop_duration=2.0", audio=False)
        report = qa_tecnico.evaluar_mp4(clip)
        self.assertFalse(report["ok"]); self.assertTrue(report["video"]["freeze_runs"])

    def test_salto_transitorio_de_un_frame_bloquea(self):
        clip = self.build("flash", "drawbox=x=0:y=0:w=iw:h=ih:color=red:t=fill:enable='between(t,2,2.01)'", audio=False, video="solid-gray")
        report = qa_tecnico.evaluar_mp4(clip)
        self.assertFalse(report["ok"]); self.assertTrue(report["video"]["transient_jumps"], report["video"])

    def test_salto_abrupto_persistente_se_detecta_fuera_de_corte(self):
        clip = self.build("step-jump", "drawbox=x=0:y=0:w=iw:h=ih:color=red:t=fill:enable='gte(t,2)'", audio=False, video="solid-gray")
        report = qa_tecnico.evaluar_mp4(clip)
        self.assertTrue(report["video"]["abrupt_jumps"], report["video"])
        self.assertTrue(any("saltos abruptos" in x for x in report["blockers"]))

    def test_corte_de_escena_declarado_no_se_penaliza(self):
        clip = self.build("scene-cut", "drawbox=x=0:y=0:w=iw:h=ih:color=red:t=fill:enable='gte(t,2)'", audio=False, video="solid-gray")
        report = qa_tecnico.evaluar_mp4(clip, scene_boundaries=[2.0])
        self.assertFalse(report["video"]["abrupt_jumps"], report["video"])

    def test_audio_demasiado_bajo_bloquea(self):
        report = qa_tecnico.evaluar_mp4(self.build("quiet", amplitude="0.005"))
        self.assertFalse(report["ok"])
        self.assertTrue(any("loudness integrado" in x for x in report["blockers"]))

    def test_true_peak_excesivo_bloquea(self):
        report = qa_tecnico.evaluar_mp4(self.build("clipped", amplitude="1.0"))
        self.assertFalse(report["ok"])
        self.assertTrue(any("true peak" in x for x in report["blockers"]))

    def test_sin_audio_bloquea(self):
        report = qa_tecnico.evaluar_mp4(self.build("no-audio", audio=False))
        self.assertFalse(report["ok"])
        self.assertTrue(any("sin stream de audio" in x for x in report["blockers"]))

    def test_configuracion_desconocida_bloquea(self):
        clip = self.build("bad-config")
        report = qa_tecnico.evaluar_mp4(clip, overrides={"inventado": 1})
        self.assertFalse(report["ok"]); self.assertIn("Configuracion desconocida", report["blockers"][0])

    def test_archivo_ausente_falla_cerrado(self):
        report = qa_tecnico.evaluar_mp4(self.root / "no-existe.mp4")
        self.assertFalse(report["ok"]); self.assertEqual(report["veredicto"], "BLOQUEADO")

if __name__ == "__main__": unittest.main(verbosity=2)
