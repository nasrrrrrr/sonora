"""yt-dlp powered probing and downloading, wrapped in Qt signals."""

from __future__ import annotations

import re
import threading
import time
from pathlib import Path

import yt_dlp
from PyQt5.QtCore import QObject, QTimer, pyqtSignal

from . import tagger
from .config import FILENAME_STYLES, Settings
from .paths import find_ffmpeg
from .util import fmt_eta, fmt_speed, pretty_error

ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")
EXTRACTOR_RE = re.compile(r"^\[[^\]]{1,40}\]\s*")

CODECS = {"mp3": "mp3", "m4a": "m4a", "flac": "flac", "wav": "wav", "opus": "opus"}

MAX_PLAYLIST_ENTRIES = 300


class Cancelled(Exception):
    """Raised from progress hooks when the user stops a download."""


def clean_error(exc) -> str:
    message = ANSI_RE.sub("", str(exc)).strip()
    message = re.sub(r"^ERROR:\s*", "", message)
    message = EXTRACTOR_RE.sub("", message)
    first_line = message.splitlines()[0] if message else ""
    return pretty_error(first_line or exc.__class__.__name__)


def _probe_options() -> dict:
    return {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "noplaylist": False,
        "extract_flat": "in_playlist",
        "socket_timeout": 25,
        "cachedir": False,
        "ignoreerrors": False,
    }


def summarize(info: dict) -> dict:
    """Normalise a yt-dlp info dict into something the UI understands."""
    if not info:
        raise ValueError("No media was found at that link.")

    is_playlist = info.get("_type") in ("playlist", "multi_video") or bool(info.get("entries"))
    if is_playlist:
        entries: list[dict] = []
        for entry in info.get("entries") or []:
            if not entry or entry.get("_type") in ("playlist", "multi_video"):
                continue
            url = entry.get("webpage_url") or entry.get("url") or ""
            video_id = entry.get("id") or ""
            if video_id and not str(url).startswith("http"):
                url = f"https://www.youtube.com/watch?v={video_id}"
            if not url:
                continue
            entries.append(
                {
                    "url": url,
                    "id": video_id,
                    "title": entry.get("title") or "Untitled",
                    "uploader": entry.get("uploader") or entry.get("channel") or "",
                    "duration": entry.get("duration"),
                }
            )
        if not entries:
            raise ValueError("This playlist looks empty or unavailable.")
        return {
            "kind": "playlist",
            "url": info.get("webpage_url") or info.get("original_url") or "",
            "title": info.get("title") or "Playlist",
            "uploader": info.get("uploader") or info.get("channel") or "",
            "thumbnail": info.get("thumbnail") or _last_thumbnail(info),
            "count": len(entries),
            "entries": entries[:MAX_PLAYLIST_ENTRIES],
        }

    thumbnail = info.get("thumbnail") or _last_thumbnail(info)
    return {
        "kind": "video",
        "id": info.get("id") or "",
        "url": info.get("webpage_url") or info.get("original_url") or "",
        "title": info.get("title") or "Untitled",
        "uploader": info.get("uploader") or info.get("channel") or "",
        "duration": info.get("duration"),
        "thumbnail": thumbnail or "",
        "upload_date": info.get("upload_date") or "",
        "view_count": info.get("view_count"),
        "is_live": bool(info.get("is_live")),
    }


def _last_thumbnail(info: dict) -> str:
    thumbs = info.get("thumbnails") or []
    if thumbs and isinstance(thumbs[-1], dict):
        return thumbs[-1].get("url") or ""
    return ""


class ProbeWorker(QObject):
    """Fetches title/thumbnail/duration for a link without downloading it."""

    result = pyqtSignal(dict)
    failed = pyqtSignal(str)

    def __init__(self, url: str, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.url = url

    def start(self) -> None:
        threading.Thread(target=self._run, daemon=True, name="sonora-probe").start()

    def _run(self) -> None:
        try:
            with yt_dlp.YoutubeDL(_probe_options()) as ydl:
                info = ydl.extract_info(self.url, download=False)
            self.result.emit(summarize(info))
        except Exception as exc:  # noqa: BLE001 - surfaced to the UI
            self.failed.emit(clean_error(exc))


class DownloadJob(QObject):
    """One conversion, running on its own thread."""

    started = pyqtSignal(dict)
    progress = pyqtSignal(int, str, str)
    finished = pyqtSignal(dict)
    failed = pyqtSignal(str)
    cancelled = pyqtSignal()

    def __init__(self, url: str, settings: Settings, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.url = url
        self.settings = settings
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_emit = 0.0
        # Filled in by the postprocessor hook: the exact file this job wrote.
        self._final_path: Path | None = None

    # -- lifecycle ---------------------------------------------------------
    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, daemon=True, name="sonora-job")
        self._thread.start()

    def cancel(self) -> None:
        self._stop.set()

    @property
    def is_cancelled(self) -> bool:
        return self._stop.is_set()

    # -- yt-dlp plumbing ---------------------------------------------------
    def _options(self, ffmpeg_dir: str) -> dict:
        ext = CODECS.get(self.settings.audio_format, "mp3")
        template = FILENAME_STYLES.get(self.settings.filename_style, "%(title)s")
        postprocessor = {"key": "FFmpegExtractAudio", "preferredcodec": ext}
        if ext == "mp3":
            postprocessor["preferredquality"] = str(self.settings.quality or "320")

        return {
            "format": "bestaudio/best",
            "outtmpl": str(Path(self.settings.output_dir) / (template + ".%(ext)s")),
            "ffmpeg_location": ffmpeg_dir,
            "postprocessors": [postprocessor],
            "noplaylist": True,
            "quiet": True,
            "no_warnings": True,
            "noprogress": True,
            "socket_timeout": 30,
            "retries": 3,
            "fragment_retries": 3,
            "concurrent_fragment_downloads": 4,
            "windowsfilenames": True,
            "overwrites": False,
            "prefer_ffmpeg": True,
            "progress_hooks": [self._on_progress],
            "postprocessor_hooks": [self._on_postprocess],
        }

    def _on_progress(self, data: dict) -> None:
        if self._stop.is_set():
            raise Cancelled()
        status = data.get("status")
        if status == "downloading":
            total = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
            done = data.get("downloaded_bytes") or 0
            percent = (done / total * 100.0) if total else 0.0
            percent = min(98.0, max(1.0, percent))
            now = time.monotonic()
            if now - self._last_emit >= 0.2 or percent >= 97.9:
                self._last_emit = now
                bits = [fmt_speed(data.get("speed")), fmt_eta(data.get("eta"))]
                detail = "  ·  ".join(bit for bit in bits if bit) or "Downloading audio…"
                self.progress.emit(int(percent), "downloading", detail)
        elif status == "finished":
            label = CODECS.get(self.settings.audio_format, "mp3").upper()
            self.progress.emit(99, "converting", f"Converting to {label}…")

    def _on_postprocess(self, data: dict) -> None:
        if self._stop.is_set():
            raise Cancelled()
        status = data.get("status")
        if status == "started":
            label = CODECS.get(self.settings.audio_format, "mp3").upper()
            self.progress.emit(99, "converting", f"Encoding {label}…")
        elif status == "finished":
            # Trust the file yt-dlp reports over guessing the newest file on disk.
            candidate = (data.get("info_dict") or {}).get("filepath") or ""
            if candidate:
                self._final_path = Path(candidate)

    def _expected_path(self, ydl: yt_dlp.YoutubeDL, info: dict, ext: str) -> Path | None:
        try:
            prepared = ydl.prepare_filename(info)
        except Exception:  # noqa: BLE001 - filename is a nicety, not critical
            return None
        if not prepared:
            return None
        return Path(prepared).with_suffix("." + ext)

    # -- worker ------------------------------------------------------------
    def _run(self) -> None:
        try:
            if self._stop.is_set():
                raise Cancelled()
            ffmpeg_dir = find_ffmpeg(self.settings.ffmpeg_path)
            if not ffmpeg_dir:
                raise RuntimeError(
                    "FFmpeg is required but was not found. Open Settings and locate ffmpeg.exe."
                )

            outdir = Path(self.settings.output_dir or "")
            outdir.mkdir(parents=True, exist_ok=True)
            ext = CODECS.get(self.settings.audio_format, "mp3")

            with yt_dlp.YoutubeDL(self._options(ffmpeg_dir)) as ydl:
                self.progress.emit(1, "preparing", "Reading video details…")
                info = ydl.extract_info(self.url, download=False)
                if not info:
                    raise RuntimeError("No media was found at that link.")
                if info.get("_type") in ("playlist", "multi_video"):
                    first = next((entry for entry in info.get("entries") or [] if entry), None)
                    if not first:
                        raise RuntimeError("This playlist is empty or unavailable.")
                    info = first

                meta = summarize(info)
                if meta.get("kind") != "video":
                    raise RuntimeError("Playlist links are expanded into individual tracks.")
                self.started.emit(meta)

                target = self._expected_path(ydl, info, ext)
                if (
                    self.settings.skip_existing
                    and target is not None
                    and target.exists()
                    and target.stat().st_size > 0
                ):
                    size = target.stat().st_size
                    self.finished.emit(
                        {"path": str(target), "meta": meta, "skipped": True, "size": size}
                    )
                    return

                if self._stop.is_set():
                    raise Cancelled()
                self.progress.emit(2, "downloading", "Downloading audio…")
                ydl.download([self.url])

            path = self._final_path if (self._final_path and self._final_path.exists()) else None
            if path is None and target is not None and target.exists():
                path = target
            if path is None:
                path = self._newest_output(outdir, ext)
            if path is None or not path.exists():
                raise RuntimeError("The conversion finished but the file could not be found.")
            if self._stop.is_set():
                raise Cancelled()

            self.progress.emit(99, "tagging", "Writing tags and cover art…")
            tagger.tag_file(path, meta, self.settings)

            self.finished.emit(
                {"path": str(path), "meta": meta, "skipped": False, "size": path.stat().st_size}
            )
        except Cancelled:
            self._stop.set()
            self.cancelled.emit()
        except Exception as exc:  # noqa: BLE001 - surfaced to the UI
            if self._stop.is_set():
                self.cancelled.emit()
            else:
                self.failed.emit(clean_error(exc))

    @staticmethod
    def _newest_output(outdir: Path, ext: str) -> Path | None:
        try:
            files = [
                path
                for path in outdir.glob(f"*.{ext}")
                if path.is_file() and time.time() - path.stat().st_mtime < 600
            ]
        except OSError:
            return None
        if not files:
            return None
        return max(files, key=lambda path: path.stat().st_mtime)


class DownloadManager(QObject):
    """Runs at most `concurrency` jobs at a time and keeps their order."""

    changed = pyqtSignal()

    def __init__(self, config, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.config = config
        self._pending: list[DownloadJob] = []
        self._active: list[DownloadJob] = []

    @property
    def active_count(self) -> int:
        return len(self._active)

    @property
    def pending_count(self) -> int:
        return len(self._pending)

    def submit(self, job: DownloadJob) -> None:
        self._pending.append(job)
        self._pump()

    def discard(self, job: DownloadJob) -> bool:
        """Drop a job that has not started yet. Returns True when it was pending."""
        if job in self._pending:
            self._pending.remove(job)
            self.changed.emit()
            return True
        return False

    def cancel_all(self) -> None:
        for job in list(self._pending) + list(self._active):
            job.cancel()

    def refresh(self) -> None:
        """Re-check the concurrency limit, e.g. after the setting changed."""
        self._pump()

    def _limit(self) -> int:
        try:
            return min(4, max(1, int(self.config.settings.concurrency)))
        except (TypeError, ValueError):
            return 2

    def _pump(self) -> None:
        while self._pending and len(self._active) < self._limit():
            job = self._pending.pop(0)
            job.finished.connect(lambda _info, current=job: self._release(current))
            job.failed.connect(lambda _msg, current=job: self._release(current))
            job.cancelled.connect(lambda current=job: self._release(current))
            self._active.append(job)
            job.start()
        self.changed.emit()

    def _release(self, job: DownloadJob) -> None:
        if job in self._active:
            self._active.remove(job)
        if job in self._pending:
            self._pending.remove(job)
        self.changed.emit()
        # Let the current signal delivery finish before starting the next job.
        QTimer.singleShot(0, self._pump)
