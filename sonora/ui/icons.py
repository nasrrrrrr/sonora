"""Crisp vector icons rendered from inline SVG (no image assets needed)."""

from __future__ import annotations

from PyQt5.QtCore import QByteArray, Qt
from PyQt5.QtGui import QIcon, QPainter, QPixmap
from PyQt5.QtSvg import QSvgRenderer

from ..core.paths import asset
from .theme import COLORS

ICONS = {
    "min": '<path d="M5 12h14"/>',
    "max": '<rect x="5.5" y="5.5" width="13" height="13" rx="2.4"/>',
    "restore": (
        '<rect x="8.5" y="3.5" width="12" height="12" rx="2.4"/>'
        '<path d="M15.5 15.5v3a2 2 0 0 1-2 2h-8a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2h3"/>'
    ),
    "close": '<path d="M6 6l12 12M18 6L6 18"/>',
    "paste": (
        '<rect x="7.5" y="4" width="9" height="3" rx="1.2"/>'
        '<path d="M9 5.5H6.5A2.5 2.5 0 0 0 4 8v10.5A2.5 2.5 0 0 0 6.5 21h11a2.5 2.5'
        ' 0 0 0 2.5-2.5V8a2.5 2.5 0 0 0-2.5-2.5H15"/>'
        '<path d="M8.5 12h7M8.5 16h4.5"/>'
    ),
    "link": (
        '<path d="M10 13.5a4 4 0 0 0 5.66 0l2.34-2.34A4 4 0 0 0 12.34 5.5L11 6.84"/>'
        '<path d="M14 10.5a4 4 0 0 0-5.66 0L6 12.84a4 4 0 0 0 5.66 5.66l1.34-1.34"/>'
    ),
    "folder": (
        '<path d="M3.5 7.5A2 2 0 0 1 5.5 5.5h3.1a2 2 0 0 1 1.6.8l1 1.2h7.3a2 2 0 0 1 2 2v7a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2z"/>'
    ),
    "open": (
        '<path d="M14 4.5h5.5V10"/><path d="M19.5 4.5L12 12"/>'
        '<path d="M18 14v4.5a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2v-10a2 2 0 0 1 2-2h4.5"/>'
    ),
    "wave": '<path d="M4 10.5v3M8 6.5v11M12 3.5v17M16 7.5v9M20 10.5v3"/>',
    "library": (
        '<rect x="3.5" y="4" width="4" height="16" rx="1.4"/>'
        '<rect x="10" y="4" width="4" height="16" rx="1.4"/>'
        '<path d="M17.6 5.3l3.1.9a1 1 0 0 1 .7 1.2l-3.3 12.3"/>'
    ),
    "sliders": (
        '<path d="M4 7h5.5M14.5 7h5.5M4 17h9.5M18.5 17h1.5"/>'
        '<circle cx="12" cy="7" r="2.3"/><circle cx="16" cy="17" r="2.3"/>'
    ),
    "search": '<circle cx="10.5" cy="10.5" r="6"/><path d="M15 15l4.5 4.5"/>',
    "copy": (
        '<rect x="9" y="9" width="11" height="11" rx="2.4"/>'
        '<path d="M15 6.5V6a2.5 2.5 0 0 0-2.5-2.5H6A2.5 2.5 0 0 0 3.5 6v6.5A2.5 2.5 0 0 0 6 15h.5"/>'
    ),
    "download": (
        '<path d="M12 4v11"/><path d="M7.5 10.5L12 15l4.5-4.5"/><path d="M4.5 19.5h15"/>'
    ),
    "check": '<path d="M5 12.5l4.5 4.5L19 7"/>',
    "play": '<path d="M8 5.2l11 6.8-11 6.8z" fill="{c}" stroke="none"/>',
    "trash": (
        '<path d="M4.5 7h15"/>'
        '<path d="M9.5 7V5.2A1.2 1.2 0 0 1 10.7 4h2.6a1.2 1.2 0 0 1 1.2 1.2V7"/>'
        '<path d="M6.5 7l.8 12a2 2 0 0 0 2 1.9h5.4a2 2 0 0 0 2-1.9L17.5 7"/>'
        '<path d="M10 11v6M14 11v6"/>'
    ),
    "warn": (
        '<path d="M12 4.5l8.6 15.2H3.4z"/><path d="M12 10v4.4"/>'
        '<circle cx="12" cy="17.2" r="0.9" fill="{c}" stroke="none"/>'
    ),
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "minus": '<path d="M5 12h14"/>',
    "music": (
        '<path d="M9 18V6.5l10-2v11"/>'
        '<circle cx="6.5" cy="18" r="2.5"/><circle cx="16.5" cy="15.5" r="2.5"/>'
    ),
    "refresh": '<path d="M20 12a8 8 0 1 1-2.34-5.66"/><path d="M20 4.5V10h-5.5"/>',
    "clock": '<circle cx="12" cy="12" r="8"/><path d="M12 8v4.5l3 1.8"/>',
}


def _svg(name: str, color: str) -> str:
    body = ICONS.get(name) or ICONS["music"]
    body = body.replace("{c}", color)
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="24" height="24">'
        f'<g fill="none" stroke="{color}" stroke-width="1.7" stroke-linecap="round" '
        f'stroke-linejoin="round">{body}</g></svg>'
    )


def pixmap(name: str, color: str = COLORS["text_dim"], size: int = 18, dpr: int = 2) -> QPixmap:
    renderer = QSvgRenderer(QByteArray(_svg(name, color).encode("utf-8")))
    pix = QPixmap(size * dpr, size * dpr)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.Antialiasing, True)
    try:
        renderer.render(painter)
    finally:
        painter.end()
    pix.setDevicePixelRatio(dpr)
    return pix


def icon(name: str, color: str = COLORS["text_dim"], size: int = 18) -> QIcon:
    return QIcon(pixmap(name, color, size))


def app_icon() -> QIcon:
    path = asset("sonora.ico")
    if path.is_file():
        return QIcon(str(path))
    return icon("wave", COLORS["accent"], 64)


def app_pixmap(size: int = 22) -> QPixmap:
    path = asset("sonora.ico")
    if path.is_file():
        icon_ = QIcon(str(path))
        pix = icon_.pixmap(size, size)
        if not pix.isNull():
            return pix
    return pixmap("wave", COLORS["accent"], size)
