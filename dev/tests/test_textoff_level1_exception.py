import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np

from central_v2.backend.orchestration.textoff_merged.level1_exception import _add_skipped_page
from central_v2.backend.orchestration.textoff_merged import level1_exception
from central_v2.backend.routes.textoff_level1_exception import candidate
from central_v2.backend.routes import textoff_level1_exception as exception_route


class Level1ExceptionTests(unittest.TestCase):
    def test_candidate_requires_failed_transparent_mask_mismatch(self):
        failure = {"status": "failed", "chapter": "4", "error": (
            "TextOff Merged Nível I: Detecção transparente divergente em page-061-065.png: "
            "relatório=4 balões, máscaras=2; ausentes=[2, 3], inesperadas=[]/0. Nível I cancelado."
        )}
        job = {"status": "failed", "results": [failure]}
        self.assertEqual(candidate(job), ("4", "page-061-065.png"))
        self.assertIsNone(candidate({"status": "completed", "results": [failure]}))
        self.assertIsNone(candidate({"status": "failed", "results": [failure, failure]}))
        self.assertIsNone(candidate({"status": "failed", "results": [
            {**failure, "error": "Falha no Cleaner V2."}]}))

    def test_route_rejects_job_from_another_work_before_starting_recovery(self):
        failed_job = {"status": "failed", "context": {"provider": "other", "manga": "work"},
                      "results": [{"chapter": "4", "status": "failed", "error": (
                          "Detecção transparente divergente em page-061-065.png: "
                          "relatório=4 balões, máscaras=2; Nível I cancelado.")}]}
        with patch.object(exception_route, "_context", return_value=("comix", "work")), \
             patch.object(exception_route, "get_job", return_value=failed_job), \
             patch.object(exception_route, "submit") as submit:
            response = exception_route.post({"failed_job": "job"}, Path("/tmp"))
        self.assertEqual(response.status, 400)
        self.assertIn("outra obra", response.body.decode("utf-8"))
        submit.assert_not_called()

    def test_route_submits_only_the_failed_page_in_the_same_work(self):
        failed_job = {"status": "failed", "context": {"provider": "comix", "manga": "work"},
                      "results": [{"chapter": "4", "status": "failed", "error": (
                          "Detecção transparente divergente em page-061-065.png: "
                          "relatório=4 balões, máscaras=2; Nível I cancelado.")}]}
        with patch.object(exception_route, "_context", return_value=("comix", "work")), \
             patch.object(exception_route, "get_job", return_value=failed_job), \
             patch.object(exception_route, "legacy_server_active", return_value=False), \
             patch.object(exception_route, "resolve_manga", return_value=Path("/tmp/work")), \
             patch.object(exception_route, "submit", return_value={"id": "new-job"}) as submit:
            response = exception_route.post({"failed_job": "failed-job"}, Path("/tmp"))
        self.assertEqual(response.status, 202)
        self.assertEqual(json.loads(response.body)["page"], "page-061-065.png")
        self.assertEqual(submit.call_args.kwargs["component"], "CLEANER-I")

    def test_other_page_failure_keeps_previous_published_output(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            first, skipped = root / "page-001-005.png", root / "page-061-065.png"
            first.write_bytes(b"first")
            skipped.write_bytes(b"skipped")
            target = root / "published" / "4"
            target.mkdir(parents=True)
            (target / "marker").write_text("original")
            with patch.object(level1_exception, "validate_selection"), \
                 patch.object(level1_exception, "images_root", return_value=root), \
                 patch.object(level1_exception.v3, "merge_output_dir", return_value=root), \
                 patch.object(level1_exception.v3, "merge_artifact_files",
                              return_value=[first, skipped]), \
                 patch.object(level1_exception, "_destination", return_value=target), \
                 patch.object(level1_exception, "clean_level1_chapter",
                              side_effect=RuntimeError("Outra página falhou")) as cleaner:
                with self.assertRaisesRegex(RuntimeError, "Outra página falhou"):
                    level1_exception.execute_level1_exception(
                        root, "4", skipped.name, lambda *_args: None, origin_job="failed-job",
                    )
            self.assertEqual(cleaner.call_args.args[0], [first])
            self.assertEqual((target / "marker").read_text(), "original")

    def test_skipped_page_is_original_with_empty_masks_and_explicit_manifest(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            first = root / "page-001-005.png"
            skipped = root / "page-061-065.png"
            cv2.imwrite(str(first), np.full((12, 8, 3), 127, dtype=np.uint8))
            cv2.imwrite(str(skipped), np.full((12, 8, 3), 200, dtype=np.uint8))
            staged = root / "stage"
            for kind in ("clean", "mask", "json"):
                (staged / kind).mkdir(parents=True)
            (staged / "clean/page-001-005_clean.png").write_bytes(first.read_bytes())
            cv2.imwrite(str(staged / "mask/page-001-005_mask.png"),
                        np.zeros((12, 8), dtype=np.uint8))
            cv2.imwrite(str(staged / "mask/page-001-005_transparent_balloons.png"),
                        np.zeros((12, 8), dtype=np.uint16))
            report = {"algorithm": "textoff_level1_balloon_transparency_gate_v4",
                      "policy": "preserve", "fail_closed": True, "model": {}, "pages_total": 1,
                      "cleaner_mask_pixels": 0, "authorized_mask_pixels": 0,
                      "authorized_percent": 0, "pages": [{
                          "source": first.name, "transparent_balloons": [],
                          "transparent_components_deferred": 0,
                          "transparent_mask_artifact": "mask/page-001-005_transparent_balloons.png",
                          "deferred_text_mask_artifact": None,
                      }]}
            (staged / "json/level1-balloon-report.json").write_text(json.dumps(report))
            (staged / "json/clean-manifest.json").write_text(json.dumps({
                "source_artifacts": [first.name],
                "clean_artifacts": ["clean/page-001-005_clean.png"],
                "mask_artifacts": ["mask/page-001-005_mask.png"],
            }))
            result, cleans, masks = _add_skipped_page([first, skipped], skipped, staged,
                                                       "failed-job", 0)
            manifest = json.loads((staged / "json/clean-manifest.json").read_text())
            self.assertEqual(result["pages_total"], 2)
            self.assertEqual(result["pages_analyzed"], 1)
            self.assertEqual(result["pages"][1]["processing_status"], "skipped_by_user_exception")
            self.assertEqual(result["pages"][1]["transparent_balloons"], [])
            self.assertEqual((staged / "clean/page-061-065_clean.png").read_bytes(), skipped.read_bytes())
            self.assertFalse(np.any(cv2.imread(str(masks[1]), cv2.IMREAD_UNCHANGED)))
            self.assertFalse(np.any(cv2.imread(
                str(staged / "mask/page-061-065_transparent_balloons.png"), cv2.IMREAD_UNCHANGED)))
            self.assertEqual(manifest["source_artifacts"], [first.name, skipped.name])
            self.assertEqual(manifest["outputs_total"], 2)
            self.assertEqual(manifest["level1"]["transparent_mask_artifacts"], [
                "mask/page-001-005_transparent_balloons.png",
                "mask/page-061-065_transparent_balloons.png",
            ])
            self.assertEqual(manifest["exceptions"][0]["origin_job"], "failed-job")
            self.assertEqual(len(cleans), 2)


if __name__ == "__main__":
    unittest.main()
