"""Exchange per-page Mapear progress between the detector and its job."""
import json
from pathlib import Path
import subprocess
import tempfile
import time


def write_page_progress(progress_file: Path, completed: int, total: int) -> None:
    pending = progress_file.with_suffix(".tmp")
    pending.write_text(json.dumps({"completed": completed, "total": total}),
                       encoding="utf-8")
    pending.replace(progress_file)


def run_worker(command: list[str], cwd: Path, progress_file: Path, on_page,
               timeout: int = 1800) -> subprocess.CompletedProcess:
    deadline = time.monotonic() + timeout
    last_page = 0
    with tempfile.TemporaryFile(mode="w+t", encoding="utf-8") as output:
        with subprocess.Popen(command, cwd=cwd, stdout=output,
                              stderr=subprocess.STDOUT, text=True) as process:
            while True:
                try:
                    process.wait(timeout=min(0.25, max(0.01, deadline - time.monotonic())))
                except subprocess.TimeoutExpired:
                    pass
                try:
                    report = json.loads(progress_file.read_text(encoding="utf-8"))
                    completed = int(report["completed"])
                    total = int(report["total"])
                    if 0 < completed <= total and completed > last_page:
                        last_page = completed
                        on_page(completed, total)
                except (OSError, ValueError, KeyError, TypeError):
                    pass
                if process.poll() is not None:
                    break
                if time.monotonic() >= deadline:
                    process.kill()
                    process.wait()
                    raise subprocess.TimeoutExpired(command, timeout)
        output.seek(0)
        return subprocess.CompletedProcess(command, process.returncode,
                                           stdout=output.read(), stderr="")
