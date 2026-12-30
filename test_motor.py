from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import motor


class KingdomsMotorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "assets").mkdir()
        (self.root / "assets" / "urraca.png").write_bytes(b"image-bytes-urraca")
        (self.root / "assets" / "arco.png").write_bytes(b"image-bytes-arco")
        self.registry = {
            "urraca": {
                "nombre": "Urraca", "alias": ["Reina Urraca"],
                "asset": "assets/urraca.png", "fuente": "archivo de prueba",
                "alto": 1250, "ancho": 520,
            },
            "arco largo": {
                "nombre": "Arco largo", "alias": ["arco de Urraca"],
                "asset": "assets/arco.png", "fuente": "archivo de prueba",
                "alto": 350, "ancho": 300,
            },
        }

    def tearDown(self):
        self.temp.cleanup()

    def test_good_script_uses_verified_audio_duration(self):
        script = '[0.0] VOZ: "Urraca entra en León."\nLLAMA personaje:Urraca zona=centro entra=crece\n'
        result = motor.motor(script, self.registry, 8.75, self.root)
        self.assertTrue(result["ok"], result["errores"])
        self.assertEqual(result["escenas"][-1]["fin"], 8.75)
        self.assertEqual(result["escenas"][0]["actores"][0]["estado_asset"], "archivo_verificado")
        self.assertEqual(len(result["escenas"][0]["actores"][0]["asset_sha256"]), 64)

    def test_missing_duration_fails_closed(self):
        script = '[0.0] VOZ: "Urraca entra."\nLLAMA personaje:Urraca\n'
        result = motor.motor(script, self.registry, asset_root=self.root)
        self.assertFalse(result["ok"])
        self.assertEqual(result["escenas"], [])
        self.assertTrue(any("duración total" in error for error in result["errores"]))

    def test_parser_rejects_unrecognized_line_instead_of_dropping_it(self):
        script = '[0.0] VOZ: "Urraca entra."\nLLAMA personaje:Urraca\nLLAMAR objeto:Arco\n'
        result = motor.motor(script, self.registry, 5.0, self.root)
        self.assertFalse(result["ok"])
        self.assertTrue(any("instrucción no reconocida" in error for error in result["errores"]))

    def test_parser_rejects_malformed_llama(self):
        script = '[0.0] VOZ: "Urraca entra."\nLLAMA personaje\n'
        result = motor.motor(script, self.registry, 5.0, self.root)
        self.assertFalse(result["ok"])
        self.assertTrue(any("LLAMA mal formada" in error for error in result["errores"]))

    def test_alias_uses_canonical_asset_and_dimensions(self):
        script = '[0.0] VOZ: "La Reina Urraca levanta el arco de Urraca."\nLLAMA personaje:"Reina Urraca"\nLLAMA objeto:"arco de Urraca" zona=derecha\n'
        result = motor.motor(script, self.registry, 5.0, self.root)
        self.assertTrue(result["ok"], result["errores"])
        actors = result["escenas"][0]["actores"]
        bow = next(actor for actor in actors if actor["tipo"] == "objeto")
        self.assertEqual(bow["asset"], "assets/arco.png")
        self.assertEqual(bow["nombre"], "Arco largo")
        self.assertEqual(bow["pos"]["ancho"], 300)

    def test_asset_sha256_mismatch_blocks_scene_generation(self):
        registry = {
            "urraca": {
                "asset": "assets/urraca.png", "sha256": "0" * 64,
                "alto": 1250, "ancho": 520,
            }
        }
        script = '[0.0] VOZ: "Urraca entra."\nLLAMA personaje:Urraca\n'
        result = motor.motor(script, registry, 5.0, self.root)
        self.assertFalse(result["ok"])
        self.assertEqual(result["escenas"], [])
        self.assertTrue(any("sha256_no_coincide" in error for error in result["errores"]))

    def test_matching_sha256_and_byte_count_pass_verification(self):
        asset = self.root / "assets" / "urraca.png"
        import hashlib
        registry = {
            "urraca": {
                "asset": "assets/urraca.png", "bytes": asset.stat().st_size,
                "sha256": hashlib.sha256(asset.read_bytes()).hexdigest(),
                "alto": 1250, "ancho": 520,
            }
        }
        script = '[0.0] VOZ: "Urraca entra."\nLLAMA personaje:Urraca\n'
        result = motor.motor(script, registry, 5.0, self.root)
        self.assertTrue(result["ok"], result["errores"])

    def test_expected_byte_count_is_checked(self):
        registry = {
            "urraca": {
                "asset": "assets/urraca.png", "bytes": 1,
                "alto": 1250, "ancho": 520,
            }
        }
        script = '[0.0] VOZ: "Urraca entra."\nLLAMA personaje:Urraca\n'
        result = motor.motor(script, registry, 5.0, self.root)
        self.assertFalse(result["ok"])
        self.assertTrue(any("bytes_no_coinciden" in error for error in result["errores"]))

    def test_nonexistent_asset_cannot_be_marked_ready_by_registry_flag(self):
        registry = {"urraca": {"asset": "assets/missing.png", "estado": "listo"}}
        script = '[0.0] VOZ: "Urraca entra."\nLLAMA personaje:Urraca\n'
        result = motor.motor(script, registry, 5.0, self.root)
        self.assertFalse(result["ok"])
        self.assertTrue(any("archivo_inexistente" in error for error in result["errores"]))

    def test_collisions_are_resolved_without_overlapping_character_boxes(self):
        script = (
            '[0.0] VOZ: "Urraca se encuentra con Leonor."\n'
            'LLAMA personaje:Urraca zona=centro entra=crece\n'
            'LLAMA personaje:Leonor zona=centro entra=avanza\n'
        )
        registry = dict(self.registry)
        registry["leonor"] = {
            "nombre": "Leonor", "asset": "assets/urraca.png",
            "alto": 1250, "ancho": 760,
        }
        result = motor.motor(script, registry, 5.0, self.root)
        self.assertTrue(result["ok"], result["errores"])
        scene = result["escenas"][0]
        characters = [actor for actor in scene["actores"] if actor["tipo"] == "personaje"]
        self.assertEqual(len(characters), 2)
        self.assertEqual(scene["encimes"], [])
        first, second = sorted(characters, key=lambda actor: actor["pos"]["x"])
        self.assertLess(first["pos"]["x"] + first["pos"]["ancho"], second["pos"]["x"])

    def test_three_characters_are_separated_and_stay_inside_canvas(self):
        script = (
            '[0.0] VOZ: "Urraca, Leonor y Alfonso se encuentran."\n'
            'LLAMA personaje:Urraca zona=centro\n'
            'LLAMA personaje:Leonor zona=centro\n'
            'LLAMA personaje:Alfonso zona=centro\n'
        )
        registry = dict(self.registry)
        for name in ("leonor", "alfonso"):
            registry[name] = {
                "nombre": name.title(), "asset": "assets/urraca.png",
                "alto": 1250, "ancho": 760,
            }
        result = motor.motor(script, registry, 6.0, self.root)
        self.assertTrue(result["ok"], result["errores"])
        characters = [actor for actor in result["escenas"][0]["actores"]
                      if actor["tipo"] == "personaje"]
        self.assertEqual(len(characters), 3)
        self.assertEqual(result["escenas"][0]["encimes"], [])
        ordered = sorted(characters, key=lambda actor: actor["pos"]["x"])
        for actor in ordered:
            self.assertGreaterEqual(actor["pos"]["x"], 0)
            self.assertLessEqual(actor["pos"]["x"] + actor["pos"]["ancho"], motor.CANVAS_WIDTH)
        for first, second in zip(ordered, ordered[1:]):
            self.assertLess(first["pos"]["x"] + first["pos"]["ancho"], second["pos"]["x"])

    def test_left_and_right_places_do_not_overlap(self):
        script = (
            '[0.0] VOZ: "Urraca domina Leon y Castilla."\n'
            'LLAMA lugar:Leon zona=izquierda entra=castillo-gloria\n'
            'LLAMA lugar:Castilla zona=derecha entra=castillo-gloria\n'
        )
        registry = {
            "leon": {"nombre": "Leon", "asset": "assets/urraca.png", "alto": 700, "ancho": 1400},
            "castilla": {"nombre": "Castilla", "asset": "assets/arco.png", "alto": 700, "ancho": 1400},
        }
        result = motor.motor(script, registry, 6.0, self.root)
        self.assertTrue(result["ok"], result["errores"])
        scene = result["escenas"][0]
        places = sorted((actor for actor in scene["actores"] if actor["tipo"] == "lugar"),
                        key=lambda actor: actor["pos"]["x"])
        self.assertEqual(len(places), 2)
        self.assertLess(places[0]["pos"]["x"] + places[0]["pos"]["ancho"], places[1]["pos"]["x"])
        self.assertEqual(scene["encimes"], [])

    def test_duplicate_timestamps_fail_closed(self):
        script = (
            '[0.0] VOZ: "Urraca llega."\nLLAMA personaje:Urraca\n'
            '[0.0] VOZ: "Urraca avanza."\nLLAMA personaje:Urraca\n'
        )
        result = motor.motor(script, self.registry, 5.0, self.root)
        self.assertFalse(result["ok"])
        self.assertEqual(result["escenas"], [])
        self.assertTrue(any("duplicadas" in error for error in result["errores"]))

    def test_cli_returns_json_and_success_exit_code(self):
        script_path = self.root / "guion.guion"
        registry_path = self.root / "inventario.json"
        script_path.write_text(
            '[0.0] VOZ: "Urraca llega."\nLLAMA personaje:Urraca\n', encoding="utf-8"
        )
        registry_path.write_text(json.dumps({"Urraca": self.registry["urraca"]}), encoding="utf-8")
        completed = subprocess.run(
            [sys.executable, str(Path(motor.__file__)), str(script_path), str(registry_path),
             "--duracion-total", "4.5", "--asset-root", str(self.root)],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        payload = json.loads(completed.stdout)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["escenas"][0]["fin"], 4.5)

    def test_nested_inventory_loads(self):
        payload = {"personajes": {"Urraca": {"asset": "assets/urraca.png", "alto": 100, "ancho": 50}}}
        path = self.root / "inventario.json"
        path.write_text(json.dumps(payload), encoding="utf-8")
        loaded = motor.cargar_registro(path)
        self.assertIn("urraca", loaded)


    def test_felipe_and_castilla_without_llama_block_scene_generation(self):
        (self.root / "assets" / "juana.png").write_bytes(b"image-bytes-juana")
        (self.root / "assets" / "felipe.png").write_bytes(b"image-bytes-felipe")
        (self.root / "assets" / "castilla.png").write_bytes(b"image-bytes-castilla")
        registry = {
            "juana": {"nombre": "Juana", "asset": "assets/juana.png", "alto": 1250, "ancho": 760},
            "felipe": {"nombre": "Felipe", "asset": "assets/felipe.png", "alto": 1250, "ancho": 760},
            "castilla": {"nombre": "Castilla", "asset": "assets/castilla.png", "alto": 700, "ancho": 1400},
        }
        script = (
            '[0.0] VOZ: "Juana se enfrenta a Felipe por Castilla."\n'
            'LLAMA personaje:Juana zona=centro entra=crece\n'
        )
        result = motor.motor(script, registry, 6.0, self.root)
        self.assertFalse(result["ok"])
        self.assertEqual(result["escenas"], [])
        self.assertTrue(any("Felipe" in error and "nombrado sin llamada visual" in error
                            for error in result["errores"]))
        self.assertTrue(any("Castilla" in error and "nombrado sin llamada visual" in error
                            for error in result["errores"]))

    def test_juana_and_carlos_are_composed_without_overlap(self):
        (self.root / "assets" / "juana.png").write_bytes(b"image-bytes-juana")
        (self.root / "assets" / "carlos.png").write_bytes(b"image-bytes-carlos")
        registry = {
            "juana": {"nombre": "Juana", "asset": "assets/juana.png", "alto": 1250, "ancho": 760},
            "carlos": {"nombre": "Carlos", "asset": "assets/carlos.png", "alto": 1250, "ancho": 760},
        }
        script = (
            '[0.0] VOZ: "Juana y Carlos se encuentran frente al castillo."\n'
            'LLAMA personaje:Juana zona=centro entra=crece\n'
            'LLAMA personaje:Carlos zona=centro entra=avanza\n'
        )
        result = motor.motor(script, registry, 6.0, self.root)
        self.assertTrue(result["ok"], result["errores"])
        scene = result["escenas"][0]
        characters = [actor for actor in scene["actores"] if actor["tipo"] == "personaje"]
        self.assertEqual(len(characters), 2)
        self.assertEqual(scene["encimes"], [])
        left, right = sorted(characters, key=lambda actor: actor["pos"]["x"])
        self.assertLessEqual(left["pos"]["x"] + left["pos"]["ancho"], right["pos"]["x"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
