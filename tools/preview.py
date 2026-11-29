"""Render the UI offscreen so layout can be inspected without a display."""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PyQt5.QtCore import Qt  # noqa: E402
from PyQt5.QtGui import QFont  # noqa: E402
from PyQt5.QtWidgets import QApplication  # noqa: E402

from sonora.core.config import Config  # noqa: E402
from sonora.ui import icons, theme  # noqa: E402
from sonora.ui.main_window import MainWindow  # noqa: E402
from sonora.ui.widgets import QueueRow  # noqa: E402


def seed(config: Config) -> None:
    now = int(time.time())
    config.history = [
        {
            "title": "Midnight City — M83 (Official Video)",
            "uploader": "M83",
            "duration": 243,
            "thumbnail": "",
            "path": "C:/Music/Sonora/Midnight City.mp3",
            "size": 8_400_000,
            "ts": now,
        },
        {
            "title": "Innerbloom (What So Not Remix)",
            "uploader": "RÜFÜS DU SOL",
            "duration": 568,
            "thumbnail": "",
            "path": "C:/Music/Sonora/Innerbloom.mp3",
            "size": 19_100_000,
            "ts": now - 86_400,
        },
        {
            "title": "Lofi study mix — 2 hours",
            "uploader": "Chillhop Music",
            "duration": 7200,
            "thumbnail": "",
            "path": "C:/Music/Sonora/Lofi study mix.mp3",
            "size": 0,
            "ts": now - 200_000,
        },
    ]


def seed_queue(window: MainWindow) -> None:
    page = window.convert_page
    samples = [
        ("Tadow", "Masego & FKJ", 306, 0, "Waiting in queue"),
        ("Redbone", "Childish Gambino", 327, 46, "downloading"),
        ("Sunset Lover", "Petit Biscuit", 208, 100, "done"),
    ]
    page._probe_seq = 7
    page._probe_url = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
    page._on_probe_result(
        {
            "kind": "video",
            "title": "Tadow · Masego & FKJ (Live from the Studio)",
            "uploader": "Masego",
            "duration": 306,
            "thumbnail": "",
        },
        7,
    )
    page.preview.show()

    for title, uploader, duration, percent, state in samples:
        row = QueueRow("https://youtube.com/watch?v=x", {"title": title, "uploader": uploader, "duration": duration})
        if state == "downloading":
            row.set_progress(percent, "downloading", "3.4 MB/s  ·  0:12s left")
        elif state == "done":
            row.set_done({"path": "", "size": 9_300_000})
        page.rows.insert(0, row)
        page.queue_layout.insertWidget(0, row)
    page._sync_queue()
    page.url_input.setText("https://www.youtube.com/watch?v=dQw4w9WgXcQ")


def seed_search(window: MainWindow) -> None:
    page = window.search_page
    page.field.setText("lofi hip hop")
    results = [
            {
                "title": "lofi hip hop radio 📚 — beats to relax/study to",
                "uploader": "Lofi Girl",
                "duration": 19_824,
                "views": 48_200_000,
                "thumbnail": "",
                "url": "https://www.youtube.com/watch?v=jfKfPfyJRdk",
            },
            {
                "title": "Midnight City — M83 (Official Video)",
                "uploader": "M83",
                "duration": 243,
                "views": 214_000_000,
                "thumbnail": "",
                "url": "https://www.youtube.com/watch?v=dX3k_QDnzHE",
            },
            {
                "title": "Tadow · Masego & FKJ (Live from the Studio)",
                "uploader": "Masego",
                "duration": 306,
                "views": 91_500_000,
                "thumbnail": "",
                "url": "https://www.youtube.com/watch?v=hC8CH0Z3L54",
            },
            {
                "title": "Innerbloom (What So Not Remix)",
                "uploader": "RÜFÜS DU SOL",
                "duration": 568,
                "views": 2_400_000,
                "thumbnail": "",
                "url": "https://www.youtube.com/watch?v=4rXfZ1Y4FJo",
            },
            {
                "title": "Sunset Lover",
                "uploader": "Petit Biscuit",
                "duration": 208,
                "views": 640_000_000,
                "thumbnail": "",
                "url": "https://www.youtube.com/watch?v=WU9rZ1g5S3Q",
            },
    ]
    page.status.setText(f"{len(results)} results")
    page._render(results)
    page.stack.setCurrentIndex(1)


def main() -> None:
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setFont(QFont(theme.font_family(), 9))
    app.setStyleSheet(theme.stylesheet())
    app.setWindowIcon(icons.app_icon())

    config = Config()
    seed(config)
    window = MainWindow(config)
    window.setAttribute(Qt.WA_DontShowOnScreen, True)
    window.resize(1160, 780)
    window.show()
    app.processEvents()

    seed_queue(window)
    seed_search(window)
    window.set_page(0)
    app.processEvents()

    out = Path(__file__).resolve().parents[1] / "build" / "preview"
    out.mkdir(parents=True, exist_ok=True)

    for index, name in enumerate(("convert", "discover", "library", "settings")):
        window.set_page(index)
        app.processEvents()
        window.grab().save(str(out / f"{name}.png"))
        print(out / f"{name}.png")

    window.close()


if __name__ == "__main__":
    main()
