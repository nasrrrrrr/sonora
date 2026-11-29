"""Write real metadata and cover art into the converted audio file."""

from __future__ import annotations

import base64
import re
import subprocess
import tempfile
import urllib.request
from pathlib import Path

from .paths import find_ffmpeg
from .util import cover_candidates

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)


def _download(url: str, timeout: int = 12) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def fetch_cover(thumbnail_url: str, ffmpeg_dir: str | None = None) -> tuple[bytes, str]:
    """Return (jpeg bytes, mime type) for the best available thumbnail."""
    if not thumbnail_url:
        return b"", ""

    data = b""
    for candidate in cover_candidates(thumbnail_url)[:4]:
        try:
            payload = _download(candidate)
        except Exception:
            continue
        if payload:
            data = payload
            break

    if not data:
        return b"", ""

    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        converted = _webp_to_jpeg(data, ffmpeg_dir)
        if converted:
            return converted, "image/jpeg"
        return b"", ""
    if data[:2] == b"\xff\xd8":
        return data, "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return data, "image/png"
    return b"", ""


def _webp_to_jpeg(data: bytes, ffmpeg_dir: str | None) -> bytes:
    directory = ffmpeg_dir or find_ffmpeg()
    if not directory:
        return b""
    exe = Path(directory) / "ffmpeg.exe"
    if not exe.is_file():
        exe = Path(directory) / "ffmpeg"
    if not exe.is_file():
        return b""
    with tempfile.TemporaryDirectory(prefix="sonora-cover-") as tmp:
        source = Path(tmp) / "cover.webp"
        target = Path(tmp) / "cover.jpg"
        try:
            source.write_bytes(data)
            subprocess.run(
                [str(exe), "-y", "-loglevel", "error", "-i", str(source), str(target)],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if target.is_file():
                return target.read_bytes()
        except Exception:
            return b""
    return b""


def _clean_artist(uploader: str) -> str:
    artist = re.sub(r"\s*-\s*Topic$", "", uploader or "").strip()
    return artist or uploader or ""


def tag_file(path: Path, meta: dict, settings) -> None:
    """Best-effort tagging; never let a metadata problem break a finished download."""
    wants_meta = bool(getattr(settings, "embed_metadata", True))
    wants_cover = bool(getattr(settings, "embed_cover", True))
    if not wants_meta and not wants_cover:
        return

    suffix = path.suffix.lower()
    if suffix == ".wav":
        return

    cover, mime = (b"", "")
    if wants_cover:
        cover, mime = fetch_cover(meta.get("thumbnail") or "", find_ffmpeg(getattr(settings, "ffmpeg_path", "")))
    if not mime:
        mime = "image/jpeg"

    fields = {
        "title": meta.get("title") or path.stem,
        "artist": _clean_artist(meta.get("uploader") or ""),
        "year": (meta.get("upload_date") or "")[:4],
        "source": meta.get("url") or "",
        "format": suffix.lstrip(".").upper(),
    }

    handlers = {
        ".mp3": _tag_mp3,
        ".m4a": _tag_mp4,
        ".mp4": _tag_mp4,
        ".flac": _tag_flac,
        ".opus": _tag_ogg,
        ".ogg": _tag_ogg,
    }
    handler = handlers.get(suffix)
    if not handler:
        return
    try:
        handler(path, fields, cover, mime, wants_meta, wants_cover)
    except Exception:
        pass


def _tag_mp3(path: Path, fields: dict, cover: bytes, mime: str, meta: bool, with_cover: bool) -> None:
    from mutagen.id3 import (  # noqa: WPS433 (imported lazily on purpose)
        APIC,
        COMM,
        ID3,
        ID3NoHeaderError,
        TALB,
        TCON,
        TDRC,
        TIT2,
        TPE1,
    )

    try:
        tags = ID3(str(path))
    except ID3NoHeaderError:
        tags = ID3()

    if meta:
        tags.delall("TIT2")
        tags.add(TIT2(encoding=3, text=fields["title"]))
        if fields["artist"]:
            tags.delall("TPE1")
            tags.add(TPE1(encoding=3, text=fields["artist"]))
            tags.delall("TALB")
            tags.add(TALB(encoding=3, text=fields["artist"]))
        if fields["year"].isdigit():
            tags.delall("TDRC")
            tags.add(TDRC(encoding=3, text=fields["year"]))
        tags.delall("TCON")
        tags.add(TCON(encoding=3, text="Audio"))
        tags.delall("COMM")
        if fields["source"]:
            tags.add(
                COMM(
                    encoding=3,
                    lang="eng",
                    desc="Source",
                    text=[f"{fields['source']} (Sonora)"],
                )
            )

    if with_cover and cover:
        tags.delall("APIC")
        tags.add(APIC(encoding=3, mime=mime, type=3, desc="Cover", data=cover))

    tags.save(str(path), v2_version=3)


def _tag_mp4(path: Path, fields: dict, cover: bytes, mime: str, meta: bool, with_cover: bool) -> None:
    from mutagen.mp4 import MP4, MP4Cover

    audio = MP4(str(path))
    if meta:
        audio["\xa9nam"] = [fields["title"]]
        if fields["artist"]:
            audio["\xa9ART"] = [fields["artist"]]
            audio["\xa9alb"] = [fields["artist"]]
        if fields["year"].isdigit():
            audio["\xa9day"] = [fields["year"]]
        if fields["source"]:
            audio["\xa9cmt"] = [f"{fields['source']} (Sonora)"]
    if with_cover and cover:
        image_format = MP4Cover.FORMAT_PNG if mime == "image/png" else MP4Cover.FORMAT_JPEG
        audio["covr"] = [MP4Cover(cover, imageformat=image_format)]
    audio.save()


def _tag_flac(path: Path, fields: dict, cover: bytes, mime: str, meta: bool, with_cover: bool) -> None:
    from mutagen.flac import FLAC, Picture

    audio = FLAC(str(path))
    if meta:
        audio["title"] = [fields["title"]]
        if fields["artist"]:
            audio["artist"] = [fields["artist"]]
            audio["album"] = [fields["artist"]]
        if fields["year"].isdigit():
            audio["date"] = [fields["year"]]
        if fields["source"]:
            audio["comment"] = [f"{fields['source']} (Sonora)"]
    if with_cover and cover:
        audio.clear_pictures()
        picture = Picture()
        picture.type = 3
        picture.mime = mime
        picture.desc = "Cover"
        picture.data = cover
        audio.add_picture(picture)
    audio.save()


def _tag_ogg(path: Path, fields: dict, cover: bytes, mime: str, meta: bool, with_cover: bool) -> None:
    from mutagen.flac import Picture
    from mutagen.oggopus import OggOpus

    audio = OggOpus(str(path))
    if meta:
        audio["title"] = [fields["title"]]
        if fields["artist"]:
            audio["artist"] = [fields["artist"]]
        if fields["year"].isdigit():
            audio["date"] = [fields["year"]]
        if fields["source"]:
            audio["comment"] = [f"{fields['source']} (Sonora)"]
    if with_cover and cover:
        picture = Picture()
        picture.type = 3
        picture.mime = mime
        picture.desc = "Cover"
        picture.data = cover
        audio["metadata_block_picture"] = [base64.b64encode(picture.write()).decode("ascii")]
    audio.save()
