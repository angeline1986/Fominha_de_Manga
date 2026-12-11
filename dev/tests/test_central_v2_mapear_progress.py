"""The Mapear job must receive progress before a chapter finishes."""
import sys
import tempfile
import unittest
from pathlib import Path

from central_v2.backend.orchestration.textoff_merged.level3_worker_process import run_worker

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


class MapearProgressTests(unittest.TestCase):
    def test_worker_reports_pages_while_still_running(self):
        with tempfile.TemporaryDirectory() as directory:
            progress = Path(directory) / "progress.json"
            script = (
                "import pathlib, sys, time\n"
                "from central_v2.backend.orchestration.textoff_merged.level3_worker_process "
                "import write_page_progress\n"
                "path = pathlib.Path(sys.argv[1])\n"
                "for page in (1, 2):\n"
                "    write_page_progress(path, page, 2)\n"
                "    time.sleep(0.5)\n"
                "print('finished')\n"
            )
            seen = []
            result = run_worker([sys.executable, "-c", script, str(progress)],
                                REPOSITORY_ROOT, progress,
                                lambda done, total: seen.append((done, total)))
            self.assertEqual(result.returncode, 0)
            self.assertEqual(seen, [(1, 2), (2, 2)])
            self.assertIn("finished", result.stdout)


if __name__ == "__main__":
    unittest.main()
