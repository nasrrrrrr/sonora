"""Small, dependency-free helpers."""

from __future__ import annotations

import re

_URL_RE = re.compile(r"https?://[^\s<>\"']+")
_YT_VIDEO_RE = re.compile(r"/vi/([\w-]+)/")
_YT_HOST_RE = re.compile(r"(youtube\.com|youtu\.be|youtube-nocookie\.com)", re.I)


def extract_urls(text: str) -> list[str]:
    """Pull every http(s) URL out of arbitrary pasted text, preserving order."""
    if not text:
        return []
    urls: list[str] = []
    for match in _URL_RE.findall(text):
        url = match.strip().rstrip(".,);]")
        if url and url not in urls:
            urls.append(url)
    if not urls:
        stripped = text.strip()
        if stripped.lower().startswith("www."):
            urls.append("https://" + stripped)
    return urls


def is_supported_url(url: str) -> bool:
    return bool(url) and bool(_YT_HOST_RE.search(url))


def fmt_duration(seconds) -> str:
    try:
        total = int(float(seconds))
    except (TypeError, ValueError):
        return ""
    if total <= 0:
        return ""
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def fmt_speed(bytes_per_second) -> str:
    try:
        value = float(bytes_per_second or 0)
    except (TypeError, ValueError):
        return ""
    if value <= 0:
        return ""
    units = ("B/s", "KB/s", "MB/s", "GB/s")
    index = 0
    while value >= 1024 and index < len(units) - 1:
        value /= 1024
        index += 1
    return f"{value:.1f} {units[index]}" if index else f"{value:.0f} B/s"


def fmt_eta(seconds) -> str:
    try:
        total = int(seconds or 0)
    except (TypeError, ValueError):
        return ""
    if total <= 0:
        return ""
    if total < 60:
        return f"{total}s left"
    minutes, secs = divmod(total, 60)
    if minutes < 60:
        return f"{minutes}m {secs:02d}s left"
    hours, minutes = divmod(minutes, 60)
    return f"{hours}h {minutes:02d}m left"


def fmt_size(num_bytes) -> str:
    try:
        value = float(num_bytes or 0)
    except (TypeError, ValueError):
        return ""
    units = ("B", "KB", "MB", "GB")
    index = 0
    while value >= 1024 and index < len(units) - 1:
        value /= 1024
        index += 1
    return f"{value:.1f} {units[index]}"


def fmt_views(count) -> str:
    try:
        value = float(count or 0)
    except (TypeError, ValueError):
        return ""
    if value <= 0:
        return ""
    if value < 1000:
        return f"{int(value)} views"
    for unit, size in (("B", 1_000_000_000), ("M", 1_000_000), ("K", 1_000)):
        if value >= size:
            short = f"{value / size:.1f}".rstrip("0").rstrip(".")
            return f"{short}{unit} views"
    return ""


def elide(text: str, limit: int = 60) -> str:
    text = text or ""
    if len(text) <= limit:
        return text
    return text[: max(1, limit - 1)].rstrip() + "…"


def short_path(path: str, limit: int = 56) -> str:
    path = str(path or "")
    if len(path) <= limit:
        return path
    keep = max(8, limit - 3)
    parts = re.split(r"([\\/])", path)
    return "…" + path[-keep:]


def cover_url(url: str) -> str:
    """Normalise a thumbnail URL to a widely supported JPEG when possible."""
    if not url:
        return ""
    if "i.ytimg.com" in url or "img.youtube.com" in url:
        match = _YT_VIDEO_RE.search(url)
        if match:
            return f"https://i.ytimg.com/vi/{match.group(1)}/maxresdefault.jpg"
    return url


def cover_candidates(url: str) -> list[str]:
    """Ordered thumbnail URLs to try, best resolution first."""
    if not url:
        return []
    out: list[str] = []
    match = _YT_VIDEO_RE.search(url)
    if match:
        video_id = match.group(1)
        for name in ("maxresdefault", "sddefault", "hqdefault"):
            candidate = f"https://i.ytimg.com/vi/{video_id}/{name}.jpg"
            if candidate not in out:
                out.append(candidate)
    normalised = cover_url(url)
    if normalised and normalised not in out:
        out.append(normalised)
    original = url if url.startswith("http") else ""
    if original and original not in out:
        out.append(original)
    return out


def pretty_error(message: str) -> str:
    """Turn terse yt-dlp errors into something a person can act on."""
    text = re.sub(r"^[\w-]{11}:\s*", "", (message or "").strip())
    lowered = text.lower()
    if "sign in to confirm" in lowered or "not a bot" in lowered:
        return "YouTube asked for a sign-in check. Try again in a moment."
    if "unavailable" in lowered or "this video is not available" in lowered:
        return "This video is unavailable — it may be private, removed or region locked."
    if "private video" in lowered:
        return "This video is private."
    if "members-only" in lowered or "join this channel" in lowered:
        return "This video is for channel members only."
    if "unsupported url" in lowered:
        return "That link isn't a supported YouTube URL."
    if "http error 429" in lowered or "too many requests" in lowered:
        return "YouTube is rate limiting requests. Wait a minute and retry."
    if "ffmpeg" in lowered:
        return "FFmpeg is missing or failed. Set its location in Settings."
    if "no space left" in lowered:
        return "The destination drive is full."
    return text[:280] or "Something went wrong."
