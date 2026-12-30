from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw

import preparador
import motor


class FakeProvider:
    name = "Museo de prueba"

    def __init__(self, candidate):
        self.candidate = candidate
        self.queries = []

    def search(self, query: str, limit: int):
        self.queries.append((query, limit))
        # Titulo realista: el museo devuelve la obra que nombra la consulta,
        # como exige el filtro de identidad exacta del preparador.
        import dataclasses
        return [dataclasses.replace(self.candidate, title=f"File:{query}.png")]


def png_bytes(size=(1200, 900), background=(120, 80, 50, 255)):
    image = Image.new("RGBA", size, background)
    draw = ImageDraw.Draw(image)
    draw.ellipse((300, 100, 900, 800), fill=(190, 160, 120, 255))
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def fake_segmenter(payload: bytes) -> bytes:
    with Image.open(BytesIO(payload)) as opened:
        image = opened.convert("RGBA")
        alpha = Image.new("L", image.size, 0)
        ImageDraw.Draw(alpha).ellipse((260, 60, 940, 860), fill=255)
        image.putalpha(alpha)
        output = BytesIO()
        image.save(output, format="PNG")
        return output.getvalue()


class PreparadorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.script = self.root / "guion.guion"
        self.script.write_text(
            '[0.0] VOZ: "Juana entra en Castilla con su arco."\n'
            'LLAMA personaje:Juana zona=centro entra=crece\n'
            'LLAMA lugar:Castilla zona=derecha entra=castillo-gloria\n'
            'LLAMA objeto:Arco zona=izquierda entra=aparece\n',
            encoding="utf-8",
        )
        self.payload = png_bytes()
        self.candidate = preparador.Candidate(
            candidate_id="commons:File:Juana.png", provider="Wikimedia Commons",
            title="File:Juana.png", page_url="https://commons.wikimedia.org/wiki/File:Juana.png",
            image_url="https://upload.wikimedia.org/fake/juana.png", license_name="CC BY-SA 4.0",
            license_url="https://creativecommons.org/licenses/by-sa/4.0/", author="Author",
            credit="Museum archive", description="Medieval portrait", object_date="1400",
            mime="image/png", width=1200, height=900, public_domain=False,
        )
        self.provider = FakeProvider(self.candidate)

    def tearDown(self):
        self.temp.cleanup()

    def test_01_plan_extracts_character_place_and_object(self):
        plan = preparador.build_asset_plan(self.script.read_text(encoding="utf-8"))
        self.assertEqual({item["nombre"] for item in plan["recursos"]}, {"Juana", "Castilla", "Arco"})

    def test_02_primary_categories_are_character_or_object(self):
        plan = preparador.build_asset_plan(self.script.read_text(encoding="utf-8"))
        by_name = {item["nombre"]: item for item in plan["recursos"]}
        self.assertEqual(by_name["Juana"]["categoria_principal"], "personaje")
        self.assertEqual(by_name["Castilla"]["categoria_principal"], "objeto")
        self.assertEqual(by_name["Arco"]["categoria_principal"], "objeto")

    def test_03_character_requires_transparency(self):
        plan = preparador.build_asset_plan(self.script.read_text(encoding="utf-8"))
        item = next(item for item in plan["recursos"] if item["nombre"] == "Juana")
        self.assertTrue(item["requiere_transparencia"])

    def test_04_scene_second_is_preserved(self):
        plan = preparador.build_asset_plan(self.script.read_text(encoding="utf-8"))
        item = next(item for item in plan["recursos"] if item["nombre"] == "Juana")
        self.assertEqual(item["escenas"][0]["segundo"], 0.0)

    def test_05_duplicate_resource_is_grouped_by_video(self):
        script = self.script.read_text(encoding="utf-8") + (
            '\n[2.0] VOZ: "Juana levanta el arco."\n'
            'LLAMA personaje:Juana zona=izquierda entra=avanza\n'
        )
        plan = preparador.build_asset_plan(script)
        juana = next(item for item in plan["recursos"] if item["nombre"] == "Juana")
        self.assertEqual(len(juana["escenas"]), 2)

    def test_06_license_accepts_cc0_and_cc_by_sa(self):
        self.assertTrue(preparador.license_allowed("CC0 1.0"))
        self.assertTrue(preparador.license_allowed("CC BY-SA 4.0"))

    def test_07_license_rejects_noncommercial_and_no_derivatives(self):
        self.assertFalse(preparador.license_allowed("CC BY-NC 4.0"))
        self.assertFalse(preparador.license_allowed("CC BY-ND 4.0"))

    def test_08_unknown_license_is_rejected(self):
        self.assertFalse(preparador.license_allowed("Unknown / not stated"))

    def test_09_cleveland_provider_accepts_only_cc0_records(self):
        payload = {"data": [
            {"id": 10, "accession_number": "10", "share_license_status": "CC0",
             "title": "Medieval sword", "url": "https://www.clevelandart.org/art/10",
             "images": {"full": {"url": "https://openaccess-cdn.clevelandart.org/10/full.jpg",
                                   "width": 1400, "height": 900}}},
            {"id": 11, "share_license_status": "Copyrighted", "title": "Restricted image",
             "images": {"web": {"url": "https://openaccess-cdn.clevelandart.org/11/web.jpg"}}},
        ]}
        with patch.object(preparador, "_get_json", return_value=payload):
            results = preparador.ClevelandProvider().search("medieval sword", 5)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].license_name.split()[0], "CC0")
        self.assertIn("openaccess-cdn.clevelandart.org", results[0].image_url)

    def test_10_met_provider_requires_public_domain_and_image(self):
        search_result = {"objectIDs": [100, 101]}
        records = [
            {"isPublicDomain": True, "primaryImage": "https://images.metmuseum.org/100.jpg",
             "objectURL": "https://www.metmuseum.org/art/collection/search/100", "title": "Medieval banner"},
            {"isPublicDomain": False, "primaryImage": "https://images.metmuseum.org/101.jpg",
             "objectURL": "https://www.metmuseum.org/art/collection/search/101", "title": "Restricted"},
        ]
        with patch.object(preparador, "_get_json", side_effect=[search_result, *records]), \
             patch.object(preparador.time, "sleep", return_value=None):
            results = preparador.MetProvider().search("medieval banner", 2)
        self.assertEqual(len(results), 1)
        self.assertTrue(results[0].public_domain)

    def test_11_commons_provider_extracts_machine_readable_license(self):
        payload = {"query": {"pages": {"1": {
            "title": "File:Medieval shield.jpg", "imageinfo": [{
                "url": "https://upload.wikimedia.org/shield.jpg",
                "thumburl": "https://upload.wikimedia.org/shield-thumb.jpg",
                "descriptionurl": "https://commons.wikimedia.org/wiki/File:Medieval_shield.jpg",
                "mime": "image/jpeg", "width": 1800, "height": 1200,
                "extmetadata": {"LicenseShortName": {"value": "CC BY-SA 4.0"},
                                "LicenseUrl": {"value": "https://creativecommons.org/licenses/by-sa/4.0/"},
                                "Artist": {"value": "Historian"},
                                "ImageDescription": {"value": "A medieval shield"}}
            }]
        }}}}
        with patch.object(preparador, "_get_json", return_value=payload):
            results = preparador.CommonsProvider().search("medieval shield", 4)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].license_name, "CC BY-SA 4.0")
        self.assertEqual(results[0].author, "Historian")

    def test_12_download_url_must_use_approved_https_host(self):
        with self.assertRaises(preparador.PreparationError):
            preparador.download_image("http://upload.wikimedia.org/fake.png")
        with self.assertRaises(preparador.PreparationError):
            preparador.download_image("https://example.com/fake.png")

    def test_13_corrupt_image_is_rejected(self):
        with self.assertRaises(preparador.PreparationError):
            preparador._image_info(b"not-an-image")

    def test_14_small_image_is_rejected(self):
        with self.assertRaises(preparador.PreparationError):
            preparador._image_info(png_bytes((100, 100)))

    def test_15_search_limits_to_two_rounds(self):
        with self.assertRaises(preparador.PreparationError):
            preparador.search_candidates(self.script, self.root / "out", rounds=3)

    def test_16_search_persists_candidates_hash_and_contact_sheet(self):
        manifest = preparador.search_candidates(
            self.script, self.root / "out", providers=[self.provider],
            downloader=lambda url: (self.payload, "image/png"), rounds=2,
        )
        juana = manifest["recursos"]["juana"]["candidatos"]
        self.assertTrue(juana)
        self.assertEqual(juana[0]["sha256"], hashlib.sha256(self.payload).hexdigest())
        self.assertTrue((self.root / "out" / manifest["recursos"]["juana"]["contact_sheet"]).is_file())

    def _searched(self):
        out = self.root / "out"
        manifest = preparador.search_candidates(
            self.script, out, providers=[self.provider],
            downloader=lambda url: (self.payload, "image/png"), rounds=1,
        )
        return out, manifest

    def test_17_prepare_fails_without_selection_for_every_resource(self):
        out, manifest = self._searched()
        selection = out / "selection.json"
        selection.write_text('{"resources": {}}', encoding="utf-8")
        result = preparador.prepare_selected(out / "asset_candidates.json", selection, segmenter=fake_segmenter)
        self.assertEqual(result["estado"], "BLOQUEADO")
        self.assertGreaterEqual(len(result["errores"]), 1)

    def test_18_source_below_eight_or_unapproved_is_rejected(self):
        out, manifest = self._searched()
        selected = {}
        for key, entry in manifest["recursos"].items():
            candidate = entry["candidatos"][0]
            selected[key] = {"candidate_id": candidate["candidate_id"], "approved": True,
                             "source_score": 7.9, "subject_match": True, "style_match": True, "estilo": "oleo_museo"}
        selection = out / "selection.json"
        selection.write_text(json.dumps({"resources": selected}), encoding="utf-8")
        result = preparador.prepare_selected(out / "asset_candidates.json", selection, segmenter=fake_segmenter)
        self.assertEqual(result["estado"], "BLOQUEADO")
        self.assertTrue(any("menor que 8/10" in error for error in result["errores"]))

    def test_19_character_cutout_must_have_real_alpha(self):
        with self.assertRaises(preparador.PreparationError):
            preparador._validate_rgba_cutout(self.payload)
        self.assertGreater(preparador._validate_rgba_cutout(fake_segmenter(self.payload))[2], 0.1)

    def test_20_prepare_creates_cutout_for_character(self):
        out, manifest = self._searched()
        selected = {}
        for key, entry in manifest["recursos"].items():
            selected[key] = {"candidate_id": entry["candidatos"][0]["candidate_id"],
                             "approved": True, "source_score": 8.5,
                             "subject_match": True, "style_match": True, "estilo": "oleo_museo",
                             "notes": "fuente e identidad comprobadas"}
        selection = out / "selection.json"
        selection.write_text(json.dumps({"resources": selected}), encoding="utf-8")
        result = preparador.prepare_selected(out / "asset_candidates.json", selection, segmenter=fake_segmenter)
        self.assertEqual(result["estado"], "LISTO_PARA_QA")
        self.assertTrue((out / "assets" / "cutouts" / "juana.png").is_file())
        self.assertTrue((out / "contact_sheets" / "prepared-juana.jpg").is_file())
        self.assertTrue((out / "qa_assets.template.json").is_file())

    def test_21_requested_bow_layer_requires_mask_and_is_written(self):
        out, manifest = self._searched()
        selected = {key: {"candidate_id": entry["candidatos"][0]["candidate_id"],
                          "approved": True, "source_score": 8.5,
                          "subject_match": True, "style_match": True, "estilo": "oleo_museo"}
                    for key, entry in manifest["recursos"].items()}
        selection = out / "selection.json"
        selection.write_text(json.dumps({"resources": selected}), encoding="utf-8")
        masks_dir = out / "masks"
        masks_dir.mkdir()
        mask = Image.new("RGBA", (1200, 900), (255, 255, 255, 0))
        ImageDraw.Draw(mask).rectangle((400, 200, 700, 700), fill=(255, 255, 255, 255))
        mask.save(masks_dir / "bow.png")
        layers = out / "layers.json"
        layers.write_text(json.dumps({"resources": {"juana": [
            {"name": "arco", "mask_path": "masks/bow.png", "required": True}
        ]}}), encoding="utf-8")
        result = preparador.prepare_selected(out / "asset_candidates.json", selection, layers, fake_segmenter)
        self.assertEqual(result["estado"], "LISTO_PARA_QA")
        layer_file = out / "assets" / "layers" / "juana" / "arco.png"
        self.assertTrue(layer_file.is_file())

    def test_22_missing_required_layer_mask_blocks(self):
        out, manifest = self._searched()
        selected = {key: {"candidate_id": entry["candidatos"][0]["candidate_id"],
                          "approved": True, "source_score": 8.5,
                          "subject_match": True, "style_match": True, "estilo": "oleo_museo"}
                    for key, entry in manifest["recursos"].items()}
        selection = out / "selection.json"
        selection.write_text(json.dumps({"resources": selected}), encoding="utf-8")
        layers = out / "layers.json"
        layers.write_text(json.dumps({"resources": {"juana": [
            {"name": "arco", "mask_path": "masks/missing.png", "required": True}
        ]}}), encoding="utf-8")
        result = preparador.prepare_selected(out / "asset_candidates.json", selection, layers, fake_segmenter)
        self.assertEqual(result["estado"], "BLOQUEADO")
        self.assertTrue(any("falta máscara" in error for error in result["errores"]))

    def test_23_final_inventory_requires_cutout_qa_above_eight(self):
        out, manifest = self._searched()
        selected = {key: {"candidate_id": entry["candidatos"][0]["candidate_id"],
                          "approved": True, "source_score": 8.5,
                          "subject_match": True, "style_match": True, "estilo": "oleo_museo"}
                    for key, entry in manifest["recursos"].items()}
        selection = out / "selection.json"
        selection.write_text(json.dumps({"resources": selected}), encoding="utf-8")
        review = preparador.prepare_selected(out / "asset_candidates.json", selection, segmenter=fake_segmenter)
        qa = {key: {"final_score": 8.4, "asset_integrity": True,
                    "cutout_integrity": True, "no_white_halo": True,
                    "identity_consistency": True, "notes": "contorno limpio y sujeto íntegro"}
              for key in review["recursos"]}
        qa["juana"]["final_score"] = 7.9
        qa_path = out / "qa_assets.json"
        qa_path.write_text(json.dumps({"resources": qa}), encoding="utf-8")
        inventory = preparador.approve_inventory(out / "cutout_review.json", qa_path)
        self.assertEqual(inventory["status"], "BLOCKED")
        self.assertFalse(inventory["ready_for_timeline"])

    def test_24_complete_inventory_contains_provenance_hash_scene_and_qa(self):
        out, manifest = self._searched()
        selected = {key: {"candidate_id": entry["candidatos"][0]["candidate_id"],
                          "approved": True, "source_score": 8.5,
                          "subject_match": True, "style_match": True, "estilo": "oleo_museo"}
                    for key, entry in manifest["recursos"].items()}
        selection = out / "selection.json"
        selection.write_text(json.dumps({"resources": selected}), encoding="utf-8")
        review = preparador.prepare_selected(out / "asset_candidates.json", selection, segmenter=fake_segmenter)
        qa = {key: {"final_score": 8.7, "asset_integrity": True,
                    "cutout_integrity": True, "no_white_halo": True,
                    "identity_consistency": True, "notes": "capa validada visualmente"}
              for key in review["recursos"]}
        qa_path = out / "qa_assets.json"
        qa_path.write_text(json.dumps({"resources": qa}), encoding="utf-8")
        inventory = preparador.approve_inventory(out / "cutout_review.json", qa_path)
        self.assertEqual(inventory["status"], "COMPLETE")
        self.assertTrue(inventory["ready_for_timeline"])
        juana = inventory["resources"]["juana"]
        for field in ("source_url", "licencia", "bytes", "sha256", "ancho", "alto", "escenas", "qa"):
            self.assertIn(field, juana)

    def test_25_inventory_from_preparador_is_consumable_by_v6_motor(self):
        out, manifest = self._searched()
        selected = {key: {"candidate_id": entry["candidatos"][0]["candidate_id"],
                          "approved": True, "source_score": 8.7,
                          "subject_match": True, "style_match": True, "estilo": "oleo_museo"}
                    for key, entry in manifest["recursos"].items()}
        selection = out / "selection.json"
        selection.write_text(json.dumps({"resources": selected}), encoding="utf-8")
        review = preparador.prepare_selected(out / "asset_candidates.json", selection, segmenter=fake_segmenter)
        qa = {key: {"final_score": 8.6, "asset_integrity": True,
                    "cutout_integrity": True, "no_white_halo": True,
                    "identity_consistency": True, "notes": "visto visual QA"}
              for key in review["recursos"]}
        qa_path = out / "qa_assets.json"
        qa_path.write_text(json.dumps({"resources": qa}), encoding="utf-8")
        inventory = preparador.approve_inventory(out / "cutout_review.json", qa_path)
        self.assertEqual(inventory["status"], "COMPLETE")
        registry = motor.cargar_registro(out / "inventory.json")
        result = motor.motor(self.script.read_text(encoding="utf-8"), registry, 6.0, out)
        self.assertTrue(result["ok"], result["errores"])
        self.assertEqual(len(result["escenas"]), 1)



if __name__ == "__main__":
    unittest.main(verbosity=2)
