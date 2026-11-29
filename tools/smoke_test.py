"""End-to-end check: probe -> download -> convert -> tag."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PyQt5.QtCore import QTimer  # noqa: E402
from PyQt5.QtWidgets import QApplication  # noqa: E402

from sonora.core.config import Settings  # noqa: E402
from sonora.core.downloader import DownloadJob, summarize  # noqa: E402

URL = "https://www.youtube.com/watch?v=jNQXAC9IVRw"


def main() -> int:
    app = QApplication(sys.argv)
    outdir = Path(tempfile.mkdtemp(prefix="sonora-test-"))
    settings = Settings(output_dir=str(outdir), audio_format="mp3", quality="192")

    job = DownloadJob(URL, settings)
    result = {"ok": False, "error": "", "path": ""}

    def on_started(meta):
        print("META:", meta.get("title"), "|", meta.get("uploader"), "|", meta.get("duration"))

    def on_progress(percent, stage, detail):
        if percent % 20 == 0:
            print(f"PROGRESS {percent}% {stage} {detail}")

    def on_finished(info):
        result["ok"] = True
        result["path"] = info.get("path", "")
        print("FINISHED:", info.get("path"), "skipped:", info.get("skipped"))
        app.quit()

    def on_failed(message):
        result["error"] = message
        print("FAILED:", message)
        app.quit()

    job.started.connect(on_started)
    job.progress.connect(on_progress)
    job.finished.connect(on_finished)
    job.failed.connect(on_failed)
    job.cancelled.connect(lambda: (print("CANCELLED"), app.quit()))

    QTimer.singleShot(0, job.start)
    QTimer.singleShot(120_000, app.quit)
    app.exec_()

    if not result["ok"]:
        return 1

    path = Path(result["path"])
    print("EXISTS:", path.is_file(), "SIZE:", path.stat().st_size if path.is_file() else 0)
    if not path.is_file() or path.stat().st_size < 10_000:
        print("FAIL: output missing or too small")
        return 1

    from mutagen.id3 import ID3

    tags = ID3(str(path))
    print("TAGGED TITLE:", tags.get("TIT2"))
    print("TAGGED ARTIST:", tags.get("TPE1"))
    covers = tags.getall("APIC")
    print("COVER BYTES:", len(covers[0].data) if covers else 0)
    if not covers or len(covers[0].data) < 1000:
        print("FAIL: cover art was not embedded")
        return 1

    for leftover in outdir.iterdir():
        print("FILE:", leftover.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
