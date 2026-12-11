"""Level II must expose page progress before the batch finishes."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from central_v2.backend.orchestration.textoff_merged import level2_batch
from central_v2.backend.orchestration.textoff_merged.level2_progress import current_progress


class Level2ProgressTests(unittest.TestCase):
    def test_single_chapter_uses_its_page_progress(self):
        with tempfile.TemporaryDirectory() as directory:
            progress_file = Path(directory) / "progress.json"
            page_file = Path(f"{progress_file}.1.json")
            page_file.write_text(json.dumps({"percent": 36, "detail": "Página 4/11"}),
                                 encoding="utf-8")
            chapter, state = current_progress(progress_file, ["20"])
            self.assertEqual(chapter, "20")
            self.assertEqual(state["percent"], 36)
            self.assertEqual(state["message"], "Cap. 20: Página 4/11")

    def test_page_files_advance_one_and_multiple_chapter_jobs(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            progress_file = root / "progress.json"
            chapters = ["19", "20"]
            snapshots = []

            def fake_process(*args, **_kwargs):
                page_file = args[4]
                number = len(snapshots)
                page_file.write_text(json.dumps({
                    "percent": (50, 40)[number], "detail": f"Página {number + 1} analisada",
                }), encoding="utf-8")
                snapshots.append(current_progress(progress_file, chapters))
                return {"integrity_ok": True}

            jobs = [{"chapter": name, "source_dir": directory, "level1_dir": directory,
                     "output_dir": directory, "report": str(root / f"{name}.json")}
                    for name in chapters]
            with patch.object(level2_batch, "process", side_effect=fake_process):
                level2_batch.process_batch(jobs, progress_file)

            self.assertEqual([(name, state["percent"]) for name, state in snapshots],
                             [("19", 25), ("20", 70)])
            self.assertEqual(snapshots[1][1]["completed"], 1)
            self.assertEqual(current_progress(progress_file, chapters)[1]["percent"], 99)


if __name__ == "__main__":
    unittest.main()
