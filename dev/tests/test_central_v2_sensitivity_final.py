"""A reviewed Sensibilizado page can replace one final page with history."""
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import urlencode

from PIL import Image

from central_v2.backend.routes.router import dispatch_get, dispatch_post
from central_v2.backend.orchestration.textoff_merged import (
    sensitivity_final_apply, sensitivity_final_review,
)
from central_v2.backend.routes import textoff_comparison
from central_v2.backend.orchestration.textoff_merged.final_consolidated import _payload
from central_v2.backend.orchestration.textoff_merged.final_consolidated_manifest import write_manifest


def png(color):
    stream = io.BytesIO()
    Image.new("RGB", (24, 32), color).save(stream, format="PNG")
    return stream.getvalue()


class SensitivityFinalTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.manga = self.root / "mangago" / "Synthetic"
        (self.manga / "IMG" / "1").mkdir(parents=True)
        merge = self.manga / "FLUXO_SECUNDARIO/02_MERGE/1"
        merge.mkdir(parents=True)
        self.original = png((255, 255, 255))
        (merge / "page.png").write_bytes(self.original)
        (merge / "merge-manifest.json").write_text(json.dumps({
            "merged_images": 1, "source_total_height": 32,
            "outputs": [{"file": "page.png", "global_start": 0, "global_end": 32}],
        }))
        level1 = self.manga / "FLUXO_SECUNDARIO/04_TEXTO_OFF/01_AUTO_CLEANER/1"
        (level1 / "clean").mkdir(parents=True)
        (level1 / "json").mkdir()
        self.level1 = png((240, 240, 240))
        (level1 / "clean/page_clean.png").write_bytes(self.level1)
        (level1 / "json/clean-manifest.json").write_text(json.dumps({
            "source_stage": "MERGE", "integrity_ok": True, "source_artifacts": ["page.png"],
            "clean_artifacts": ["clean/page_clean.png"], "outputs_total": 1,
        }))
        final = self.manga / "FLUXO_SECUNDARIO/04_TEXTO_OFF/07_CONSOLIDADO_FINAL/1"
        final.mkdir(parents=True)
        self.current = png((220, 220, 220))
        (final / "page.png").write_bytes(self.current)
        row = {"page": "page.png", "artifact": "page.png",
               "sha256": hashlib.sha256(self.current).hexdigest(),
               "origin": "AUTO_CLEANER", "treatment": None}
        write_manifest(final, _payload(self.manga, "1", {"page.png": row}, [], "baseline"))
        listing = dispatch_get("/api/textoff/comparison?provider=mangago&manga=Synthetic&chapter=1&step=1",
                               self.root)
        self.version = json.loads(listing.body)["pages"][0]["version"]
        self.identity = {"provider": "mangago", "manga": "Synthetic", "chapter": "1",
                         "page": "page.png", "comparison_version": self.version,
                         "sensitivity": "12.5"}
        self.candidate = png((255, 245, 245))

    def test_select_review_apply_and_history_preserve_previous_page(self):
        with patch.object(sensitivity_final_review, "preview_bytes", return_value=self.candidate), \
             patch.object(sensitivity_final_apply, "preview_bytes", return_value=self.candidate):
            response = dispatch_post("/api/textoff/sensitivity/final/proposal", self.identity, self.root)
            self.assertEqual(response.status, 200, response.body)
            proposal = json.loads(response.body)
            self.assertFalse(proposal["same_as_current"])
            for side, expected in (("current", self.current), ("candidate", self.candidate)):
                url = proposal[f"{side}_image_url"]
                image = dispatch_get(url, self.root)
                self.assertEqual((image.status, image.body), (200, expected))
            applied = dispatch_post("/api/textoff/sensitivity/final/apply",
                                    {**self.identity, "version": proposal["version"],
                                     "confirmed": True}, self.root)
            self.assertEqual(applied.status, 200, applied.body)
            final = self.manga / "FLUXO_SECUNDARIO/04_TEXTO_OFF/07_CONSOLIDADO_FINAL/1"
            self.assertEqual((final / "page.png").read_bytes(), self.candidate)
            manifest = json.loads((final / "json/final-manifest.json").read_text())
            row = manifest["pages"]["page.png"]
            self.assertEqual(row["origin"], "AUTO_CLEANER_SENSIBILIZADO")
            self.assertEqual(row["comparison_mode"], "level1")
            self.assertEqual(row["sensitivity_percent"], 12.5)
            self.assertEqual((final / row["sensitivity_snapshot"]).read_bytes(), self.candidate)
            history = manifest["history"][-1]
            self.assertEqual((final / history["archived_artifact"]).read_bytes(), self.current)
            self.assertEqual((final.parent.parent / "01_AUTO_CLEANER/1/clean/page_clean.png").read_bytes(),
                             self.level1)
            stale = dispatch_post("/api/textoff/sensitivity/final/apply",
                                  {**self.identity, "version": proposal["version"],
                                   "confirmed": True}, self.root)
            self.assertEqual(stale.status, 409)

    def test_rejects_unconfirmed_or_stale_selection_without_writing(self):
        with patch.object(sensitivity_final_review, "preview_bytes", return_value=self.candidate):
            self.assertEqual(dispatch_post("/api/textoff/sensitivity/final/apply",
                {**self.identity, "version": "bad", "confirmed": False}, self.root).status, 400)
            self.assertEqual(dispatch_post("/api/textoff/sensitivity/final/proposal",
                {**self.identity, "comparison_version": "old"}, self.root).status, 409)
        final = self.manga / "FLUXO_SECUNDARIO/04_TEXTO_OFF/07_CONSOLIDADO_FINAL/1"
        self.assertEqual((final / "page.png").read_bytes(), self.current)

    def test_check_preview_and_apply_use_the_check_pair(self):
        merge = self.manga / "FLUXO_SECUNDARIO/02_MERGE/1/page.png"
        reviewed = merge.parent / "check-result.png"
        reviewed.write_bytes(png((210, 210, 210)))
        pair = {"name": "page.png", "before": merge, "after": reviewed}
        identity = {**self.identity, "comparison_version": sensitivity_final_review.pair_version(pair),
                    "mode": "check"}

        def check_pairs(_manga, _chapter, _step, *, check=False):
            self.assertTrue(check)
            return [pair]

        with patch.object(sensitivity_final_review, "comparison_pairs", side_effect=check_pairs), \
             patch.object(sensitivity_final_apply, "comparison_pairs", side_effect=check_pairs), \
             patch.object(textoff_comparison, "comparison_pairs", side_effect=check_pairs), \
             patch.object(sensitivity_final_review, "preview_bytes", return_value=self.candidate), \
             patch.object(sensitivity_final_apply, "preview_bytes", return_value=self.candidate), \
             patch.object(textoff_comparison, "preview_bytes", return_value=self.candidate):
            query = urlencode({"provider": "mangago", "manga": "Synthetic", "chapter": "1", "step": "1",
                "comparisonMode": "check", "scope": "check", "layout": "pair", "page": "0",
                "version": identity["comparison_version"], "side": "sensitized", "sensitivity": "12.5"})
            self.assertEqual(dispatch_get(f"/api/textoff/comparison/image?{query}", self.root).body,
                             self.candidate)
            proposal_response = dispatch_post("/api/textoff/sensitivity/final/proposal", identity, self.root)
            self.assertEqual(proposal_response.status, 200, proposal_response.body)
            proposal = json.loads(proposal_response.body)
            applied = dispatch_post("/api/textoff/sensitivity/final/apply",
                {**identity, "version": proposal["version"], "confirmed": True}, self.root)
            self.assertEqual(applied.status, 200, applied.body)
        final = self.manga / "FLUXO_SECUNDARIO/04_TEXTO_OFF/07_CONSOLIDADO_FINAL/1/page.png"
        self.assertEqual(final.read_bytes(), self.candidate)
        manifest = json.loads((final.parent / "json/final-manifest.json").read_text())
        self.assertEqual(manifest["pages"]["page.png"]["comparison_mode"], "check")


if __name__ == "__main__":
    unittest.main()
