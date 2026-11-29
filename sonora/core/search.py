"""YouTube search, so links can be grabbed without leaving Sonora."""

from __future__ import annotations

import threading

import yt_dlp
from PyQt5.QtCore import QObject, pyqtSignal

from .downloader import clean_error

SEARCH_LIMIT = 20

SEARCH_OPTIONS = {
    "quiet": True,
    "no_warnings": True,
    "skip_download": True,
    "extract_flat": "in_playlist",
    "noplaylist": True,
    "socket_timeout": 20,
    "cachedir": False,
}


def normalize(info: dict | None) -> list[dict]:
    """Turn a flat yt-dlp search result into plain rows for the UI."""
    results: list[dict] = []
    for entry in (info or {}).get("entries") or []:
        if not entry:
            continue
        video_id = str(entry.get("id") or "")
        url = entry.get("webpage_url") or entry.get("url") or ""
        if not str(url).startswith("http"):
            if not video_id:
                continue
            url = f"https://www.youtube.com/watch?v={video_id}"

        thumbnail = entry.get("thumbnail") or ""
        if not thumbnail and video_id:
            thumbnail = f"https://i.ytimg.com/vi/{video_id}/mqdefault.jpg"

        results.append(
            {
                "id": video_id,
                "url": url,
                "title": entry.get("title") or "Untitled",
                "uploader": entry.get("uploader") or entry.get("channel") or "",
                "duration": entry.get("duration"),
                "views": entry.get("view_count"),
                "thumbnail": thumbnail,
            }
        )
    return results


class SearchWorker(QObject):
    """Runs one YouTube search off the UI thread."""

    finished = pyqtSignal(str, list)
    failed = pyqtSignal(str, str)

    def __init__(self, query: str, limit: int = SEARCH_LIMIT, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.query = query
        self.limit = limit

    def start(self) -> None:
        threading.Thread(target=self._run, daemon=True, name="sonora-search").start()

    def _run(self) -> None:
        try:
            with yt_dlp.YoutubeDL(dict(SEARCH_OPTIONS)) as ydl:
                info = ydl.extract_info(f"ytsearch{self.limit}:{self.query}", download=False)
            self.finished.emit(self.query, normalize(info))
        except Exception as exc:  # noqa: BLE001 - surfaced to the UI
            self.failed.emit(self.query, clean_error(exc))
