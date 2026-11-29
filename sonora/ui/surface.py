"""Flat monochrome surfaces: the window background and card panels."""

from __future__ import annotations

from PyQt5.QtCore import QRectF, Qt
from PyQt5.QtGui import QColor, QPainter, QPainterPath, QPen
from PyQt5.QtWidgets import QWidget

from .theme import COLORS


def _mix(base: str, target: str, amount: float) -> QColor:
    """Blend two hex colours; amount 0 keeps base, 1 becomes target."""
    amount = max(0.0, min(1.0, amount))
    start = QColor(base)
    end = QColor(target)
    return QColor(
        round(start.red() + (end.red() - start.red()) * amount),
        round(start.green() + (end.green() - start.green()) * amount),
        round(start.blue() + (end.blue() - start.blue()) * amount),
    )


def paint_panel(widget: QWidget, radius: int = 12, soft: bool = False, hover: float = 0.0) -> None:
    """Paint a flat panel with a hairline border. `hover` brightens it slightly."""
    width, height = widget.width(), widget.height()
    if width < 4 or height < 4:
        return

    painter = QPainter(widget)
    painter.setRenderHint(QPainter.Antialiasing, True)

    corner = max(2.0, min(float(radius), width / 2.0, height / 2.0))
    rect = QRectF(0.5, 0.5, max(1, width - 1), max(1, height - 1))
    path = QPainterPath()
    path.addRoundedRect(rect, corner, corner)

    base = COLORS["card_soft"] if soft else COLORS["card"]
    painter.fillPath(path, _mix(base, COLORS["card_hover"], hover))

    edge = _mix(
        COLORS["border_soft"] if soft else COLORS["border"],
        COLORS["text_dim"],
        hover * 0.3,
    )
    painter.setBrush(Qt.NoBrush)
    painter.setPen(QPen(edge, 1.0))
    painter.drawPath(path)
    painter.end()


class RootSurface(QWidget):
    """Window background: flat near-black with a hairline outline."""

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(COLORS["bg"]))
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 18), 1.0))
        painter.drawRect(self.rect().adjusted(0, 0, -1, -1))
        painter.end()
