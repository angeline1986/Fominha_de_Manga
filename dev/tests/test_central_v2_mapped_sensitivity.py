"""Mapped sensitivity changes only the chosen balloon in the final page."""
from io import BytesIO
import json
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

from central_v2.backend.routes.router import dispatch_get, dispatch_post
from central_v2.backend.orchestration.textoff_merged import (
    mapped_sensitivity_review, mapped_sensitivity_source,
)
from central_v2.backend.orchestration.textoff_merged.final_consolidated import _payload
from central_v2.backend.orchestration.textoff_merged.final_consolidated_manifest import write_manifest
from central_v2.backend.orchestration.textoff_merged.level3_query import _candidate_pages


def png(color):
    stream = BytesIO()
    Image.new("RGB", (12, 12), color).save(stream, format="PNG")
    return stream.getvalue()


class MappedSensitivityTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.manga = self.root / "mangago/Synthetic"
        (self.manga / "IMG/1").mkdir(parents=True)
        merge = self.manga / "FLUXO_SECUNDARIO/02_MERGE/1"
        merge.mkdir(parents=True)
        self.original = png((0, 0, 0))
        self.cleaned = png((255, 255, 255))
        (merge / "page.png").write_bytes(self.original)
        self.final = self.manga / "FLUXO_SECUNDARIO/04_TEXTO_OFF/07_CONSOLIDADO_FINAL/1"
        self.final.mkdir(parents=True)
        (self.final / "page.png").write_bytes(self.original)
        row = {"page": "page.png", "artifact": "page.png",
               "sha256": sha256(self.original).hexdigest(), "origin": "AUTO_CLEANER"}
        write_manifest(self.final, _payload(self.manga, "1", {"page.png": row}, [], "baseline"))
        mapear = self.manga / "FLUXO_SECUNDARIO/04_TEXTO_OFF/02_MAPEAR/1/json"
        mapear.mkdir(parents=True)
        (mapear / "styled-balloon-report.json").write_text(json.dumps({
            "pages": [{"source": "page_clean.png", "styled_balloon_candidates": [
                {"bbox": [2, 3, 4, 5], "candidate_type": "soft_gradient"}]}]}))
        sommelier = self.manga / "FLUXO_SECUNDARIO/04_TEXTO_OFF/BUBBLE_SOMMELIER/1"
        sommelier.mkdir(parents=True)
        (sommelier / "report.json").write_text("{}")

    def test_mapear_apply_preserves_pixels_outside_box_and_archives_previous(self):
        identity = {"provider": "mangago", "manga": "Synthetic", "chapter": "1",
                    "source": "page_clean.png", "origin": "mapear", "candidate": "0",
                    "sensitivity": "9.5"}
        with patch.object(mapped_sensitivity_source, "mapear_input_image",
                          return_value=self.manga / "FLUXO_SECUNDARIO/02_MERGE/1/page.png"), \
             patch.object(mapped_sensitivity_review, "preview_bytes", return_value=self.cleaned):
            response = dispatch_post("/api/textoff/sensitivity/mapped/proposal", identity, self.root)
            self.assertEqual(response.status, 200, response.body)
            proposal = json.loads(response.body)
            self.assertEqual(proposal["box"], [2, 3, 6, 8])
            for side, color in (("current", (0, 0, 0)), ("candidate", (255, 255, 255))):
                image = dispatch_get(proposal[f"{side}_image_url"], self.root)
                self.assertEqual(image.status, 200)
                with Image.open(BytesIO(image.body)) as crop:
                    self.assertEqual(crop.getpixel((0, 0))[:3], color)
            applied = dispatch_post("/api/textoff/sensitivity/mapped/apply",
                {**identity, "version": proposal["version"], "confirmed": True}, self.root)
            self.assertEqual(applied.status, 200, applied.body)
            with Image.open(self.final / "page.png") as final:
                self.assertEqual(final.getpixel((3, 4))[:3], (255, 255, 255))
                self.assertEqual(final.getpixel((0, 0))[:3], (0, 0, 0))
                self.assertEqual(final.getpixel((8, 8))[:3], (0, 0, 0))
            manifest = json.loads((self.final / "json/final-manifest.json").read_text())
            history = manifest["history"][-1]
            self.assertEqual((self.final / history["archived_artifact"]).read_bytes(), self.original)
            stale = dispatch_post("/api/textoff/sensitivity/mapped/apply",
                {**identity, "version": proposal["version"], "confirmed": True}, self.root)
            self.assertEqual(stale.status, 409)

    def test_check_area_preview_works_before_final_exists(self):
        identity = {"provider": "mangago", "manga": "Synthetic", "chapter": "1",
                    "source": "page.png", "origin": "check", "candidate": "check-area-01",
                    "sensitivity": "2"}
        report = {"occurrences": [{"id": "check-area-01",
            "box_normalized": {"left": 2 / 12, "top": 3 / 12,
                               "width": 4 / 12, "height": 5 / 12}}]}
        (self.final / "json/final-manifest.json").unlink()
        pair = {"name": "page.png", "after": self.manga / "FLUXO_SECUNDARIO/02_MERGE/1/page.png"}
        with patch.object(mapped_sensitivity_source, "comparison_pairs", return_value=[pair]), \
             patch.object(mapped_sensitivity_source, "load_check_page", return_value=report), \
             patch.object(mapped_sensitivity_review, "preview_bytes", return_value=self.cleaned):
            response = dispatch_post("/api/textoff/sensitivity/mapped/proposal", identity, self.root)
            self.assertEqual(response.status, 200, response.body)
            proposal = json.loads(response.body)
            self.assertFalse(proposal["can_apply"])
            self.assertEqual(dispatch_get(proposal["candidate_image_url"], self.root).status, 200)
            self.assertEqual(dispatch_post("/api/textoff/sensitivity/mapped/apply",
                {**identity, "version": proposal["version"], "confirmed": True}, self.root).status, 400)

    def test_apply_keeps_existing_final_edits_where_cleaner_did_not_change_source(self):
        identity = {"provider": "mangago", "manga": "Synthetic", "chapter": "1",
                    "source": "page_clean.png", "origin": "mapear", "candidate": "0",
                    "sensitivity": "9.5"}
        current = Image.new("RGB", (12, 12), (0, 0, 0))
        current.putpixel((4, 4), (0, 0, 255))
        cleaned = Image.new("RGB", (12, 12), (0, 0, 0))
        cleaned.putpixel((3, 4), (255, 255, 255))
        buffer = BytesIO()
        cleaned.save(buffer, format="PNG")
        current.save(self.final / "page.png")
        row = {"page": "page.png", "artifact": "page.png",
               "sha256": sha256((self.final / "page.png").read_bytes()).hexdigest(),
               "origin": "LABORATORIO"}
        write_manifest(self.final, _payload(self.manga, "1", {"page.png": row}, [], "baseline"))
        with patch.object(mapped_sensitivity_source, "mapear_input_image",
                          return_value=self.manga / "FLUXO_SECUNDARIO/02_MERGE/1/page.png"), \
             patch.object(mapped_sensitivity_review, "preview_bytes", return_value=buffer.getvalue()):
            proposal = json.loads(dispatch_post(
                "/api/textoff/sensitivity/mapped/proposal", identity, self.root).body)
            result = dispatch_post("/api/textoff/sensitivity/mapped/apply",
                {**identity, "version": proposal["version"], "confirmed": True}, self.root)
            self.assertEqual(result.status, 200, result.body)
        with Image.open(self.final / "page.png") as image:
            self.assertEqual(image.getpixel((3, 4))[:3], (255, 255, 255))
            self.assertEqual(image.getpixel((4, 4))[:3], (0, 0, 255))

    def test_mapear_display_index_stays_bound_to_original_report_index(self):
        chapter_dir = self.manga / "FLUXO_SECUNDARIO/04_TEXTO_OFF/02_MAPEAR/1"
        report_path = chapter_dir / "json/styled-balloon-report.json"
        report = json.loads(report_path.read_text())
        report["pages"][0]["styled_balloon_candidates"].insert(0, None)
        report_path.write_text(json.dumps(report))
        with patch("central_v2.backend.orchestration.textoff_merged.transparent_check_adapter.load_suggestions",
                   return_value=[]):
            pages = _candidate_pages(chapter_dir, self.manga, "1")
        self.assertEqual(pages[0]["candidates"][0]["report_index"], 1)

    def test_transparent_suggestion_in_mapear_can_open_preview(self):
        identity = {"provider": "mangago", "manga": "Synthetic", "chapter": "1",
                    "source": "page_clean.png", "origin": "transparent",
                    "candidate": "transparent-1", "sensitivity": "2"}
        report = self.manga / "FLUXO_SECUNDARIO/04_TEXTO_OFF/02_RECONHECER_TRANSPARENTES/1/json/transparent-recognition.json"
        report.parent.mkdir(parents=True)
        report.write_text("{}")
        suggestion = {"id": "transparent-1", "page": "page.png",
                      "box": {"left": 2 / 12, "top": 3 / 12,
                              "width": 4 / 12, "height": 5 / 12}}
        with patch.object(mapped_sensitivity_source, "load_suggestions", return_value=[suggestion]), \
             patch.object(mapped_sensitivity_source, "mapear_input_image",
                          return_value=self.manga / "FLUXO_SECUNDARIO/02_MERGE/1/page.png"), \
             patch.object(mapped_sensitivity_review, "preview_bytes", return_value=self.cleaned):
            response = dispatch_post("/api/textoff/sensitivity/mapped/proposal", identity, self.root)
        self.assertEqual(response.status, 200, response.body)
        self.assertEqual(json.loads(response.body)["box"], [2, 3, 6, 8])


if __name__ == "__main__":
    unittest.main()
