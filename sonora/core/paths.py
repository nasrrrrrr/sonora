"""Filesystem locations and external tool discovery."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

APP_NAME = "Sonora"
APP_VERSION = "2.2.0"
APP_TAGLINE = "YouTube audio, beautifully converted."


def resource_path(*parts: str) -> Path:
    """Resolve a bundled resource both in development and inside a PyInstaller build."""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return Path(base).joinpath(*parts)
    return Path(__file__).resolve().parents[2].joinpath(*parts)


def asset(*parts: str) -> Path:
    return resource_path("assets", *parts)


def app_data_dir() -> Path:
    root = os.environ.get("APPDATA")
    base = Path(root) if root else Path.home() / ".local" / "share"
    path = base / APP_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def cache_dir() -> Path:
    path = app_data_dir() / "cache"
    path.mkdir(parents=True, exist_ok=True)
    return path


def log_dir() -> Path:
    path = app_data_dir() / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def bundled_ffmpeg_dir() -> Path:
    return resource_path("ffmpeg")


def find_ffmpeg(override: str = "") -> str | None:
    """Return the directory that holds ffmpeg.exe, or None when it is missing."""
    candidates: list[Path] = []

    if override:
        candidate = Path(override).expanduser()
        if candidate.is_file():
            candidates.append(candidate.parent)
        elif candidate.is_dir():
            candidates.append(candidate)

    candidates.append(bundled_ffmpeg_dir())

    on_path = shutil.which("ffmpeg")
    if on_path:
        candidates.append(Path(on_path).parent)

    for fallback in (
        r"C:\ffmpeg\bin",
        r"C:\Program Files\ffmpeg\bin",
        r"C:\Program Files (x86)\ffmpeg\bin",
        str(Path.home() / "ffmpeg" / "bin"),
        str(Path.home() / "scoop" / "shims"),
    ):
        candidates.append(Path(fallback))

    for directory in candidates:
        try:
            if (directory / "ffmpeg.exe").is_file() or (directory / "ffmpeg").is_file():
                return str(directory)
        except OSError:
            continue
    return None
