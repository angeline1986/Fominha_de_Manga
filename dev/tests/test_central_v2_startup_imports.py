"""Opening the home page must not import processing dependencies."""
import subprocess
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


class StartupImportTests(unittest.TestCase):
    def test_home_requests_do_not_load_feature_routes(self):
        script = (
            "import pathlib, sys, tempfile\n"
            "import central_v2.backend.server\n"
            "from central_v2.backend.routes.router import dispatch_get\n"
            "with tempfile.TemporaryDirectory() as output:\n"
            "    assert dispatch_get('/').status == 200\n"
            "    assert dispatch_get('/_app/app.js').status == 200\n"
            "    assert dispatch_get('/api/catalog', pathlib.Path(output)).status == 200\n"
            "heavy = ('cv2', 'fitz', 'pymupdf', "
            "'central_v2.backend.routes.get_dispatch', "
            "'central_v2.backend.routes.post_dispatch')\n"
            "assert not [name for name in heavy if name in sys.modules]\n"
        )
        result = subprocess.run([sys.executable, "-c", script], cwd=ROOT,
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
