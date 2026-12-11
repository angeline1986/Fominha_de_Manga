import json
from types import SimpleNamespace
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np

from central_v2.backend.orchestration.textoff_merged import level1_cleaner
from central_v2.backend.orchestration.textoff_merged.transparency_artifacts import (
    LEVEL1_ARTIFACT_ALGORITHM, _bind_mask_labels, _transparent_balloon_masks,
    save_deferred_artifacts,
)


class MergedLevel1AdapterTests(unittest.TestCase):
    def test_level1_uses_cleaner_and_promotes_transparency_artifacts_without_legacy_level2(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "page-001-005.png"
            source.write_bytes(b"source")
            target = root / "MERGED_NIVEL_I" / "1"

            def fake_cleaner(images, work, *_args):
                input_dir, output_dir = work / "input", work / "output"
                input_dir.mkdir()
                output_dir.mkdir()
                clean = output_dir / "page-001-005_clean.png"
                mask = output_dir / "page-001-005_mask.png"
                clean.write_bytes(b"clean")
                mask.write_bytes(b"mask")
                return input_dir, output_dir, [clean], [mask]

            report = {
                "algorithm": LEVEL1_ARTIFACT_ALGORITHM, "policy": "preserve-transparent",
                "fail_closed": True, "model": {"task": "segment"}, "pages_total": 1,
                "cleaner_mask_pixels": 100, "authorized_mask_pixels": 40,
                "authorized_percent": 40, "pages": [{
                    "source": source.name, "transparent_balloons": [{"balloon": 1}],
                    "transparent_components_deferred": 1,
                    "component_decisions": [{"component": 1, "reason": "transparent_balloon_deferred"}],
                }],
            }

            def fake_authorization(_images, output_dir, _raw, report_path, *_args, **_kwargs):
                page = report["pages"][0]
                page["transparent_balloons"][0]["mask_label"] = 1
                page["transparent_mask_artifact"] = "mask/page-001-005_transparent_balloons.png"
                page["deferred_text_mask_artifact"] = "mask/page-001-005_deferred_text.png"
                page["deferred_text_mask_pixels"] = 25
                (output_dir / Path(page["transparent_mask_artifact"]).name).write_bytes(b"labels")
                (output_dir / Path(page["deferred_text_mask_artifact"]).name).write_bytes(b"deferred")
                report_path.write_text(json.dumps(report), encoding="utf-8")
                return report

            with patch.object(level1_cleaner, "run_panel_cleaner", side_effect=fake_cleaner), \
                 patch.object(level1_cleaner, "run_balloon_authorization", side_effect=fake_authorization):
                result = level1_cleaner.clean_level1_chapter(
                    [source], target, source_stage="MERGE", progress_job=None, chapter_name="1",
                )

            manifest = json.loads((target / "json" / "clean-manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(result["level2_pending_pages"], [source.name])
            self.assertEqual(manifest["level2"]["status"], "not_run")
            self.assertEqual(manifest["level1"]["transparent_balloons_total"], 1)
            self.assertEqual(manifest["level1"]["transparent_mask_artifacts"], [
                "mask/page-001-005_transparent_balloons.png",
            ])
            self.assertEqual(manifest["level1"]["deferred_text_mask_artifacts"], [
                "mask/page-001-005_deferred_text.png",
            ])
            self.assertGreaterEqual(manifest["execution"]["duration_seconds"], 0)
            self.assertEqual(manifest["execution"]["duration_scope"],
                             "chapter_total_including_validation_and_promotion")
            self.assertTrue((target / "mask" / "page-001-005_transparent_balloons.png").is_file())
            self.assertTrue((target / "mask" / "page-001-005_deferred_text.png").is_file())
            self.assertTrue((target / "clean" / "page-001-005_clean.png").is_file())

    def test_each_transparent_detection_gets_its_mask_label(self):
        polygons = [np.array([[5, 5], [30, 5], [30, 30], [5, 30]]),
                    np.array([[35, 35], [60, 35], [60, 60], [35, 60]]),
                    np.array([[65, 65], [95, 65], [95, 95], [65, 95]])]
        prediction = SimpleNamespace(masks=SimpleNamespace(xy=polygons))
        image = np.full((100, 100, 3), 255, dtype=np.uint8)
        raw_mask = np.zeros((100, 100), dtype=np.uint8)
        raw_mask[10:20, 10:20] = 255
        with patch(
            "central_v2.backend.orchestration.textoff_merged.transparency_artifacts.policy.measure_transparency",
            side_effect=[{"transparent": True}, {"transparent": False}, {"transparent": True}],
        ) as measure:
            _labels, _combined, mapping = _transparent_balloon_masks(
                image, raw_mask, prediction, cv2, np
            )
        self.assertEqual(measure.call_count, 3)
        for call in measure.call_args_list:
            self.assertIs(call.args[0], image)
            self.assertIs(call.args[2], raw_mask)
        mapping[1]["bbox"] = [5, 5, 26, 26]
        mapping[3]["bbox"] = [65, 65, 31, 31]
        balloons = [{"balloon": 1, "bbox": [5, 5, 26, 26]}, {"balloon": 3, "bbox": [65, 65, 31, 31]}]
        _bind_mask_labels(balloons, mapping, "page.png")
        self.assertEqual([mapping[item]["mask_label"] for item in (1, 3)], [1, 2])
        self.assertEqual([item["mask_label"] for item in balloons], [1, 2])

    def test_missing_detection_to_mask_mapping_fails_closed(self):
        with self.assertRaisesRegex(RuntimeError, "Rótulo da máscara transparente ausente"):
            _bind_mask_labels([{"balloon": 2, "bbox": [1, 2, 3, 4]}], {}, "page.png")

    def test_nested_transparent_balloons_keep_both_reported_labels(self):
        inner = np.array([[20, 20], [40, 20], [40, 40], [20, 40]])
        outer = np.array([[10, 10], [80, 10], [80, 80], [10, 80]])
        prediction = SimpleNamespace(masks=SimpleNamespace(xy=[inner, outer]))
        image = np.full((100, 100, 3), 255, dtype=np.uint8)
        raw_mask = np.zeros((100, 100), dtype=np.uint8)
        with patch(
            "central_v2.backend.orchestration.textoff_merged.transparency_artifacts.policy.measure_transparency",
            return_value={"transparent": True},
        ):
            labels, combined, mapping = _transparent_balloon_masks(
                image, raw_mask, prediction, cv2, np
            )
        self.assertEqual([mapping[index]["mask_label"] for index in (1, 2)], [1, 2])
        self.assertGreater(np.count_nonzero(labels == 1), 0)
        self.assertGreater(np.count_nonzero(labels == 2), 0)
        self.assertEqual(labels[30, 30], 1)
        self.assertTrue(combined[30, 30])

    def test_fully_overlapping_detection_is_recorded_for_diagnosis(self):
        polygon = np.array([[10, 10], [40, 10], [40, 40], [10, 40]])
        prediction = SimpleNamespace(masks=SimpleNamespace(xy=[polygon, polygon]))
        image = np.full((60, 60, 3), 255, dtype=np.uint8)
        skipped = []
        with patch(
            "central_v2.backend.orchestration.textoff_merged.transparency_artifacts.policy.measure_transparency",
            return_value={"transparent": True},
        ):
            labels, _combined, mapping = _transparent_balloon_masks(
                image, np.zeros((60, 60), dtype=np.uint8), prediction, cv2, np, skipped=skipped,
            )
        self.assertEqual(list(mapping), [1])
        self.assertEqual(skipped, [(2, [10, 10, 31, 31])])
        self.assertGreater(np.count_nonzero(labels == 1), 0)

    def test_count_mismatch_reports_counts_and_ignored_detection(self):
        polygon = np.array([[10, 10], [40, 10], [40, 40], [10, 40]])
        prediction = SimpleNamespace(masks=SimpleNamespace(xy=[polygon, polygon]))
        model = SimpleNamespace(task="segment", names={0: "balloon"},
                                predict=lambda **_kwargs: [prediction])
        source = Path("page-061-065.png")
        report = {"pages": [{"source": source.name, "transparent_balloons": [
            {"balloon": 1, "bbox": [10, 10, 31, 31]},
            {"balloon": 2, "bbox": [10, 10, 31, 31]},
        ]}]}
        with (patch("huggingface_hub.hf_hub_download", return_value="model.pt"),
              patch("ultralytics.YOLO", return_value=model),
              patch("cv2.imread", side_effect=[np.full((60, 60, 3), 255, dtype=np.uint8),
                                                np.zeros((60, 60), dtype=np.uint8)]),
              patch("central_v2.backend.orchestration.textoff_merged.transparency_artifacts.policy.measure_transparency",
                    return_value={"transparent": True})):
            with self.assertRaisesRegex(RuntimeError, "relatório=2 balões, máscaras=1") as failure:
                save_deferred_artifacts([source], [Path("raw-mask.png")], Path("."), report)
        self.assertIn("sem pixels livres=[(2, [10, 10, 31, 31])]", str(failure.exception))


if __name__ == "__main__":
    unittest.main()
