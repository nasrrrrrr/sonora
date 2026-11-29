"""Persistent settings and history."""

from __future__ import annotations

import json
import os
import time
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from .paths import APP_NAME, app_data_dir

FILENAME_STYLES = {
    "title": "%(title)s",
    "artist_title": "%(artist,creator,uploader)s - %(title)s",
    "title_channel": "%(title)s [%(channel,uploader)s]",
}

FILENAME_LABELS = [
    ("title", "Title"),
    ("artist_title", "Artist – Title"),
    ("title_channel", "Title [Channel]"),
]

AUDIO_FORMATS = ["mp3", "m4a", "flac", "wav", "opus"]

QUALITY_PRESETS = [
    ("320", "320k"),
    ("256", "256k"),
    ("192", "192k"),
    ("128", "128k"),
    ("0", "Best"),
]

MAX_HISTORY = 400


def default_output_dir() -> str:
    home = Path.home()
    for folder in ("Music", "Downloads", "Documents"):
        candidate = home / folder
        if candidate.exists():
            return str(candidate / APP_NAME)
    return str(home / APP_NAME)


@dataclass
class Settings:
    output_dir: str = ""
    audio_format: str = "mp3"
    quality: str = "320"
    concurrency: int = 2
    embed_cover: bool = True
    embed_metadata: bool = True
    skip_existing: bool = True
    notify: bool = True
    check_updates: bool = True
    auto_open: bool = False
    filename_style: str = "title"
    ffmpeg_path: str = ""

    def sanitized(self) -> "Settings":
        if not self.output_dir:
            self.output_dir = default_output_dir()
        if self.audio_format not in AUDIO_FORMATS:
            self.audio_format = "mp3"
        if self.quality not in dict(QUALITY_PRESETS):
            self.quality = "320"
        if self.filename_style not in FILENAME_STYLES:
            self.filename_style = "title"
        try:
            self.concurrency = min(4, max(1, int(self.concurrency)))
        except (TypeError, ValueError):
            self.concurrency = 2
        return self


class Config:
    """Loads and saves the single JSON document that backs the app."""

    def __init__(self) -> None:
        self.path: Path = app_data_dir() / "settings.json"
        self.settings = Settings(output_dir=default_output_dir())
        self.history: list[dict] = []
        self.geometry: str = ""
        self._load()

    def _load(self) -> None:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if not isinstance(raw, dict):
            return

        stored = raw.get("settings") or {}
        if isinstance(stored, dict):
            defaults = Settings()
            known = {field.name for field in fields(Settings)}
            for key, value in stored.items():
                if key not in known:
                    continue
                # Ignore values of the wrong shape so a hand-edited file can't crash the app.
                expected = type(getattr(defaults, key))
                if expected is bool and not isinstance(value, bool):
                    continue
                if expected is int and (isinstance(value, bool) or not isinstance(value, int)):
                    continue
                if expected is str and not isinstance(value, str):
                    continue
                setattr(self.settings, key, value)
        self.settings.sanitized()

        history = raw.get("history")
        if isinstance(history, list):
            self.history = [item for item in history if isinstance(item, dict)][:MAX_HISTORY]

        geometry = raw.get("geometry")
        if isinstance(geometry, str):
            self.geometry = geometry

    def save(self) -> None:
        payload = {
            "app": APP_NAME,
            "version": 2,
            "saved_at": int(time.time()),
            "settings": asdict(self.settings),
            "history": self.history[:MAX_HISTORY],
            "geometry": self.geometry,
        }
        temp = self.path.with_suffix(".tmp")
        try:
            temp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
            os.replace(temp, self.path)
        except OSError:
            try:
                temp.unlink(missing_ok=True)
            except OSError:
                pass

    def add_history(self, record: dict) -> None:
        path = record.get("path") or ""
        if path:
            self.history = [item for item in self.history if item.get("path") != path]
        self.history.insert(0, record)
        self.history = self.history[:MAX_HISTORY]
        self.save()

    def remove_history(self, path: str) -> None:
        self.history = [item for item in self.history if item.get("path") != path]
        self.save()

    def clear_history(self) -> None:
        self.history = []
        self.save()

    def reset_settings(self) -> None:
        ffmpeg_path = self.settings.ffmpeg_path
        self.settings = Settings(output_dir=default_output_dir(), ffmpeg_path=ffmpeg_path)
        self.save()
