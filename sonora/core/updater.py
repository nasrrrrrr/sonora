"""GitHub release updates: check, download, install."""

from __future__ import annotations

import json
import os
import tempfile
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from PyQt5.QtCore import QObject, pyqtSignal

from .paths import APP_NAME, APP_VERSION

REPO = "nasrrrrrr/sonora"

API = "https://api.github.com/repos/{repo}/releases/latest"
TIMEOUT = 12
CHUNK = 64 * 1024


class UpdateError(Exception):
    pass


@dataclass(frozen=True)
class Release:
    version: str
    tag: str
    notes: str
    asset_name: str
    asset_url: str
    size: int


def parse_version(text: str) -> tuple[int, ...]:
    parts: list[int] = []
    for chunk in str(text).strip().lstrip("vV").split("."):
        digits = "".join(ch for ch in chunk if ch.isdigit())
        parts.append(int(digits or 0))
    return tuple(parts) or (0,)


def is_newer(remote: str, local: str = APP_VERSION) -> bool:
    a = parse_version(remote)
    b = parse_version(local)
    length = max(len(a), len(b))
    return a + (0,) * (length - len(a)) > b + (0,) * (length - len(b))


def latest_release(timeout: int = TIMEOUT) -> Release | None:
    """Return the newest release when it is newer than this build."""
    if not REPO:
        raise UpdateError("Updates aren't configured for this build.")
    request = urllib.request.Request(
        API.format(repo=REPO),
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"{APP_NAME}/{APP_VERSION}",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.load(response)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise UpdateError(f"GitHub returned error {exc.code}.") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise UpdateError("Couldn't reach GitHub.") from exc
    except ValueError as exc:
        raise UpdateError("GitHub sent an unexpected response.") from exc

    version = str(payload.get("tag_name") or "").lstrip("vV")
    if not version or not is_newer(version):
        return None

    for asset in payload.get("assets") or []:
        name = str(asset.get("name") or "")
        url = str(asset.get("browser_download_url") or "")
        if name.lower().startswith("sonorasetup") and name.lower().endswith(".exe") and url:
            return Release(
                version=version,
                tag=str(payload.get("tag_name") or ""),
                notes=str(payload.get("body") or ""),
                asset_name=name,
                asset_url=url,
                size=int(asset.get("size") or 0),
            )
    return None


class UpdateCheck(QObject):
    """Checks the latest release off the UI thread."""

    found = pyqtSignal(object)
    failed = pyqtSignal(str)

    def start(self) -> None:
        threading.Thread(target=self._run, daemon=True, name="sonora-update-check").start()

    def _run(self) -> None:
        try:
            release = latest_release()
        except UpdateError as exc:
            self.failed.emit(str(exc))
            return
        except Exception:  # noqa: BLE001 - never let a check crash the app
            self.failed.emit("Couldn't check for updates.")
            return
        self.found.emit(release)


class UpdateDownload(QObject):
    """Downloads the release installer off the UI thread."""

    progress = pyqtSignal(int, int)
    finished = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(self, release: Release) -> None:
        super().__init__()
        self.release = release

    def start(self) -> None:
        threading.Thread(target=self._run, daemon=True, name="sonora-update-download").start()

    def _run(self) -> None:
        folder = Path(tempfile.gettempdir()) / "SonoraUpdate"
        destination = folder / self.release.asset_name
        partial = destination.with_suffix(".part")
        try:
            folder.mkdir(parents=True, exist_ok=True)
            request = urllib.request.Request(
                self.release.asset_url,
                headers={"User-Agent": f"{APP_NAME}/{APP_VERSION}"},
            )
            with urllib.request.urlopen(request, timeout=60) as response, partial.open("wb") as handle:
                total = int(response.headers.get("Content-Length") or self.release.size or 0)
                done = 0
                while True:
                    block = response.read(CHUNK)
                    if not block:
                        break
                    handle.write(block)
                    done += len(block)
                    self.progress.emit(done, total)
            if self.release.size and partial.stat().st_size != self.release.size:
                raise UpdateError("The download was incomplete.")
            os.replace(partial, destination)
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            partial.unlink(missing_ok=True)
            self.failed.emit("The download failed. Check your connection and try again.")
            return
        except UpdateError as exc:
            partial.unlink(missing_ok=True)
            self.failed.emit(str(exc))
            return
        self.finished.emit(str(destination))
