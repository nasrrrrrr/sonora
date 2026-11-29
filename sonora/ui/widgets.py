"""Custom widgets that give Sonora its look."""

from __future__ import annotations

import hashlib
import os
import urllib.request
from collections import OrderedDict
from pathlib import Path

from PyQt5.QtCore import (
    QEasingCurve,
    QObject,
    QPropertyAnimation,
    QRectF,
    QRunnable,
    QSize,
    Qt,
    QThreadPool,
    QTimer,
    pyqtProperty,
    pyqtSignal,
)
from PyQt5.QtGui import (
    QColor,
    QCursor,
    QIcon,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PyQt5.QtWidgets import (
    QAbstractButton,
    QButtonGroup,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..core.paths import cache_dir
from ..core.util import fmt_duration, fmt_size
from . import icons
from .surface import paint_panel
from .theme import COLORS

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)


# --------------------------------------------------------------------------- #
# primitives
# --------------------------------------------------------------------------- #
class Card(QFrame):
    """Flat panel with a hairline border and a subtle hover lift."""

    clicked = pyqtSignal()

    def __init__(self, parent: QWidget | None = None, soft: bool = False) -> None:
        super().__init__(parent)
        self.setObjectName("CardSoft" if soft else "Card")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self._soft = soft
        self._glow = 0.0
        self._glow_anim = QPropertyAnimation(self, b"glow", self)
        self._glow_anim.setDuration(190)
        self._glow_anim.setEasingCurve(QEasingCurve.OutCubic)

    def _get_glow(self) -> float:
        return self._glow

    def _set_glow(self, value: float) -> None:
        self._glow = float(value)
        self.update()

    glow = pyqtProperty(float, fget=_get_glow, fset=_set_glow)

    def _animate_glow(self, target: float) -> None:
        self._glow_anim.stop()
        self._glow_anim.setStartValue(self._glow)
        self._glow_anim.setEndValue(target)
        self._glow_anim.start()

    def enterEvent(self, event) -> None:  # noqa: N802 - Qt naming
        self._animate_glow(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802 - Qt naming
        # Moving onto a child fires Leave too, so re-check where the cursor really is.
        QTimer.singleShot(50, self._sync_hover)
        super().leaveEvent(event)

    def _sync_hover(self) -> None:
        if not self.isVisible():
            return
        inside = self.rect().contains(self.mapFromGlobal(QCursor.pos()))
        self._animate_glow(1.0 if inside else 0.0)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        paint_panel(self, radius=12, soft=self._soft, hover=self._glow)


def divider() -> QFrame:
    line = QFrame()
    line.setObjectName("Divider")
    line.setFixedHeight(1)
    return line


def icon_button(
    name: str,
    color: str = COLORS["text_dim"],
    size: int = 18,
    box: int = 34,
    tooltip: str = "",
) -> QPushButton:
    button = QPushButton()
    button.setObjectName("Icon")
    button.setFixedSize(box, box)
    button.setIcon(icons.icon(name, color, size))
    button.setIconSize(QSize(size, size))
    button.setCursor(Qt.PointingHandCursor)
    if tooltip:
        button.setToolTip(tooltip)
    return button


def ghost_button(text: str, tooltip: str = "") -> QPushButton:
    button = QPushButton(text)
    button.setObjectName("Ghost")
    button.setCursor(Qt.PointingHandCursor)
    if tooltip:
        button.setToolTip(tooltip)
    return button


class ElidedLabel(QLabel):
    """QLabel that shortens itself instead of forcing the layout wider."""

    def __init__(self, text: str = "", mode: int = Qt.ElideRight, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._full = text or ""
        self._mode = mode
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setMinimumWidth(0)
        self._apply()

    def full_text(self) -> str:
        return self._full

    def setText(self, text: str) -> None:  # noqa: N802 - Qt naming
        self._full = text or ""
        self.setToolTip(self._full if len(self._full) > 42 else "")
        self._apply()

    def _apply(self) -> None:
        width = max(0, self.width())
        if width <= 8:
            super().setText(self._full)
            return
        super().setText(self.fontMetrics().elidedText(self._full, self._mode, width))

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().resizeEvent(event)
        self._apply()

    def showEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().showEvent(event)
        QTimer.singleShot(0, self._apply)


class ThumbCache(QObject):
    """Small disk+memory cache for artwork, filled in the background."""

    ready = pyqtSignal(str)
    _instance: "ThumbCache | None" = None

    @classmethod
    def instance(cls) -> "ThumbCache":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def __init__(self) -> None:
        super().__init__()
        self._pool = QThreadPool()
        self._pool.setMaxThreadCount(4)
        self._pending: set[str] = set()
        self._pixmaps: "OrderedDict[str, QPixmap]" = OrderedDict()
        self._signals = _FetchSignals()
        self._signals.done.connect(self._on_done)

    def pixmap(self, url: str) -> QPixmap | None:
        if not url:
            return None
        pix = self._pixmaps.get(url)
        if pix is not None:
            self._pixmaps.move_to_end(url)
        return pix

    def request(self, url: str) -> None:
        if not url or url in self._pending:
            return
        self._pending.add(url)
        target = cache_dir() / (hashlib.sha1(url.encode("utf-8")).hexdigest() + ".img")
        self._pool.start(_FetchTask(url, self._signals, target))

    def _on_done(self, url: str, data: bytes) -> None:
        self._pending.discard(url)
        if data:
            pix = QPixmap()
            if pix.loadFromData(data) and not pix.isNull():
                self._pixmaps[url] = pix
                while len(self._pixmaps) > 240:
                    self._pixmaps.popitem(last=False)
        self.ready.emit(url)


class _FetchSignals(QObject):
    done = pyqtSignal(str, bytes)


class _FetchTask(QRunnable):
    def __init__(self, url: str, signals: _FetchSignals, target: Path) -> None:
        super().__init__()
        self.url = url
        self.signals = signals
        self.target = target

    def run(self) -> None:
        data = b""
        try:
            if self.target.is_file() and self.target.stat().st_size > 512:
                data = self.target.read_bytes()
            else:
                request = urllib.request.Request(self.url, headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(request, timeout=15) as response:
                    data = response.read()
                if data:
                    self.target.write_bytes(data)
        except Exception:
            data = b""
        try:
            self.signals.done.emit(self.url, data)
        except RuntimeError:
            pass


class Thumbnail(QWidget):
    def __init__(
        self,
        width: int = 112,
        height: int = 63,
        radius: int = 8,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setFixedSize(width, height)
        self._radius = radius
        self._pixmap: QPixmap | None = None
        self._url = ""
        self._cache = ThumbCache.instance()
        self._cache.ready.connect(self._on_ready)

    def set_url(self, url: str) -> None:
        self._url = url or ""
        self._pixmap = self._cache.pixmap(self._url) if self._url else None
        if self._url and self._pixmap is None:
            self._cache.request(self._url)
        self.update()

    def clear(self) -> None:
        self._url = ""
        self._pixmap = None
        self.update()

    def _on_ready(self, url: str) -> None:
        if url != self._url:
            return
        self._pixmap = self._cache.pixmap(url)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(0, 0, self.width(), self.height())
        path = QPainterPath()
        path.addRoundedRect(rect, self._radius, self._radius)
        painter.setClipPath(path)

        if self._pixmap and not self._pixmap.isNull():
            scaled = self._pixmap.scaled(
                self.size(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation
            )
            x = max(0, (scaled.width() - self.width()) // 2)
            y = max(0, (scaled.height() - self.height()) // 2)
            painter.drawPixmap(0, 0, scaled, x, y, self.width(), self.height())
        else:
            painter.fillPath(path, QColor("#141414"))
            glyph = icons.pixmap("music", "#333333", max(16, int(self.height() * 0.34)))
            logical_w = int(glyph.width() / glyph.devicePixelRatio())
            logical_h = int(glyph.height() / glyph.devicePixelRatio())
            painter.drawPixmap((self.width() - logical_w) // 2, (self.height() - logical_h) // 2, glyph)

        painter.setClipping(False)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 18), 1.0))
        painter.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), self._radius, self._radius)
        painter.end()


class ProgressBar(QWidget):
    """Animated, gradient-filled progress bar."""

    def __init__(self, height: int = 5, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(height)
        self._value = 0.0
        self._target = 0.0
        self._color = QColor(COLORS["accent"])
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)

    def set_value(self, value: float, animate: bool = True) -> None:
        self._target = max(0.0, min(100.0, float(value)))
        if not animate:
            self._value = self._target
            self.update()
            return
        self._ensure_timer()

    def set_color(self, color: str) -> None:
        self._color = QColor(color)
        self.update()

    def _ensure_timer(self) -> None:
        if not self._timer.isActive():
            self._timer.start()

    def _tick(self) -> None:
        delta = self._target - self._value
        self._value += delta * 0.22
        if abs(delta) < 0.3:
            self._value = self._target
            if self._target < 99.0:
                self._timer.stop()
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(0, 0, self.width(), self.height())
        radius = self.height() / 2.0
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#1E1E1E"))
        painter.drawRoundedRect(rect, radius, radius)

        width = rect.width() * (self._value / 100.0)
        if width > 1.5:
            fill = QRectF(0, 0, max(width, self.height()), rect.height())
            painter.setBrush(self._color)
            painter.drawRoundedRect(fill, radius, radius)
        painter.end()


class ToggleSwitch(QAbstractButton):
    def __init__(self, checked: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(44, 26)
        self._knob = 1.0 if checked else 0.0
        self._animation = QPropertyAnimation(self, b"knob", self)
        self._animation.setDuration(170)
        self._animation.setEasingCurve(QEasingCurve.OutCubic)
        self.toggled.connect(self._animate)

    def _get_knob(self) -> float:
        return self._knob

    def _set_knob(self, value: float) -> None:
        self._knob = float(value)
        self.update()

    knob = pyqtProperty(float, fget=_get_knob, fset=_set_knob)

    def _animate(self, checked: bool) -> None:
        self._animation.stop()
        self._animation.setStartValue(self._knob)
        self._animation.setEndValue(1.0 if checked else 0.0)
        self._animation.start()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setPen(Qt.NoPen)
        on = self.isChecked()

        track = QRectF(0, 0, self.width(), self.height())
        painter.setBrush(QColor(COLORS["accent"]) if on else QColor("#262626"))
        painter.drawRoundedRect(track, self.height() / 2.0, self.height() / 2.0)

        diameter = self.height() - 6.0
        x = 3.0 + self._knob * (self.width() - diameter - 6.0)
        painter.setBrush(QColor("#0A0A0A") if on else QColor("#8A8A8A"))
        painter.drawEllipse(QRectF(x, 3.0, diameter, diameter))
        painter.end()


class SegmentedControl(QWidget):
    changed = pyqtSignal(str)

    def __init__(
        self,
        options: list[tuple[str, str]],
        current: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("Segmented")
        self.setAttribute(Qt.WA_StyledBackground, True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(3, 3, 3, 3)
        layout.setSpacing(2)

        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._buttons: dict[str, QPushButton] = {}
        self._value = current or (options[0][0] if options else "")

        for value, label in options:
            button = QPushButton(label)
            button.setObjectName("SegItem")
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            button.setChecked(value == self._value)
            button.clicked.connect(lambda _checked=False, v=value: self._select(v))
            self._group.addButton(button)
            layout.addWidget(button, 1)
            self._buttons[value] = button

    def _select(self, value: str) -> None:
        if value == self._value:
            return
        self._value = value
        self.changed.emit(value)

    def value(self) -> str:
        return self._value

    def set_value(self, value: str, emit: bool = False) -> None:
        if value not in self._buttons:
            return
        self._buttons[value].setChecked(True)
        changed = value != self._value
        self._value = value
        if emit and changed:
            self.changed.emit(value)


class Stepper(QWidget):
    changed = pyqtSignal(int)

    def __init__(
        self,
        value: int = 2,
        minimum: int = 1,
        maximum: int = 4,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._minimum = minimum
        self._maximum = maximum
        self._value = min(maximum, max(minimum, int(value)))

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)

        self._minus = icon_button("minus", COLORS["text_dim"], 14, 28)
        self._label = QLabel(str(self._value))
        self._label.setObjectName("Chip")
        self._label.setAlignment(Qt.AlignCenter)
        self._label.setFixedWidth(38)
        self._plus = icon_button("plus", COLORS["text_dim"], 14, 28)

        layout.addWidget(self._minus)
        layout.addWidget(self._label)
        layout.addWidget(self._plus)

        self._minus.clicked.connect(lambda: self._step(-1))
        self._plus.clicked.connect(lambda: self._step(1))
        self._sync()

    def _step(self, delta: int) -> None:
        new_value = min(self._maximum, max(self._minimum, self._value + delta))
        if new_value == self._value:
            return
        self._value = new_value
        self._sync()
        self.changed.emit(self._value)

    def _sync(self) -> None:
        self._label.setText(str(self._value))
        self._minus.setEnabled(self._value > self._minimum)
        self._plus.setEnabled(self._value < self._maximum)

    def value(self) -> int:
        return self._value

    def set_value(self, value: int) -> None:
        self._value = min(self._maximum, max(self._minimum, int(value)))
        self._sync()


class TitleBar(QFrame):
    DOUBLE_CLICK_MS = 400

    def __init__(self, window) -> None:
        super().__init__(window)
        self.setObjectName("TitleBar")
        self.setFixedHeight(46)
        self._window = window
        self._drag_offset = None

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 0, 8, 0)
        layout.setSpacing(10)

        mark = QLabel()
        mark.setPixmap(icons.app_pixmap(20))
        layout.addWidget(mark)

        title = QLabel("Sonora")
        title.setObjectName("H2")
        layout.addWidget(title)
        layout.addStretch(1)

        self._buttons: dict[str, QPushButton] = {}
        for name, tooltip, slot, object_name in (
            ("min", "Minimize", window.showMinimized, "Win"),
            ("max", "Maximize", self._toggle_maximize, "Win"),
            ("close", "Close", window.close, "WinClose"),
        ):
            button = QPushButton()
            button.setObjectName(object_name)
            button.setFixedSize(36, 30)
            button.setIcon(icons.icon(name, COLORS["text_dim"], 14))
            button.setIconSize(QSize(14, 14))
            button.setToolTip(tooltip)
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(slot)
            layout.addWidget(button)
            self._buttons[name] = button

    def _toggle_maximize(self) -> None:
        if self._window.isMaximized():
            self._window.showNormal()
        else:
            self._window.showMaximized()

    def sync_maximize(self, maximized: bool) -> None:
        button = self._buttons["max"]
        button.setIcon(icons.icon("restore" if maximized else "max", COLORS["text_dim"], 14))
        button.setToolTip("Restore" if maximized else "Maximize")

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if event.button() == Qt.LeftButton and not self._window.isMaximized():
            self._drag_offset = event.globalPos() - self._window.frameGeometry().topLeft()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if self._drag_offset is not None and event.buttons() & Qt.LeftButton:
            self._window.move(event.globalPos() - self._drag_offset)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt naming
        self._drag_offset = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if event.button() == Qt.LeftButton:
            self._toggle_maximize()
        super().mouseDoubleClickEvent(event)


class Toast(QFrame):
    """Transient message that floats above the content."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("Toast")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(13, 9, 16, 9)
        layout.setSpacing(9)

        self._icon = QLabel()
        layout.addWidget(self._icon)
        self._label = QLabel()
        self._label.setObjectName("ToastText")
        layout.addWidget(self._label)

        self._effect = QGraphicsOpacityEffect(self)
        self._effect.setOpacity(0.0)
        self.setGraphicsEffect(self._effect)

        self._animation = QPropertyAnimation(self._effect, b"opacity", self)
        self._animation.setDuration(170)
        self._animation.setEasingCurve(QEasingCurve.OutCubic)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._fade_out)
        self.hide()

    def show_message(self, text: str, kind: str = "info") -> None:
        color = {
            "success": COLORS["success"],
            "error": COLORS["danger"],
            "warn": COLORS["warn"],
        }.get(kind, COLORS["accent"])
        glyph = {"success": "check", "error": "warn", "warn": "warn"}.get(kind, "music")
        self._icon.setPixmap(icons.pixmap(glyph, color, 15))
        self._label.setText(text)
        self.adjustSize()
        self.reposition()
        self.show()
        self.raise_()
        self._timer.stop()
        self._animation.stop()
        self._animation.setStartValue(self._effect.opacity())
        self._animation.setEndValue(1.0)
        self._animation.start()
        self._timer.start(2600)

    def reposition(self) -> None:
        parent = self.parentWidget()
        if not parent:
            return
        x = max(14, (parent.width() - self.width()) // 2)
        y = max(14, parent.height() - self.height() - 26)
        self.move(x, y)

    def _fade_out(self) -> None:
        self._animation.stop()
        self._animation.setStartValue(self._effect.opacity())
        self._animation.setEndValue(0.0)
        self._animation.finished.connect(self._on_faded)

    def _on_faded(self) -> None:
        try:
            self._animation.finished.disconnect(self._on_faded)
        except TypeError:
            pass
        if self._effect.opacity() < 0.05:
            self.hide()


class QueueRow(Card):
    cancel_requested = pyqtSignal()
    remove_requested = pyqtSignal(object)

    def __init__(self, url: str, meta: dict | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._url = url
        self._state = "queued"
        self._path = ""
        self.setFixedHeight(88)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 11, 12, 11)
        layout.setSpacing(12)

        self.thumb = Thumbnail(104, 58, radius=8)
        layout.addWidget(self.thumb, 0, Qt.AlignVCenter)

        middle = QVBoxLayout()
        middle.setContentsMargins(0, 0, 0, 0)
        middle.setSpacing(4)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(8)
        self.title = ElidedLabel("Fetching details…", Qt.ElideRight)
        self.title.setObjectName("H3")
        self.chip = QLabel("")
        self.chip.setObjectName("Chip")
        self.chip.hide()
        top.addWidget(self.title, 1)
        top.addWidget(self.chip, 0, Qt.AlignVCenter)
        middle.addLayout(top)

        self.status = ElidedLabel("Waiting in queue", Qt.ElideRight)
        self.status.setObjectName("Dim")
        middle.addWidget(self.status)

        self.bar = ProgressBar(4)
        self.bar.set_value(0, animate=False)
        self.bar.hide()
        middle.addWidget(self.bar)

        layout.addLayout(middle, 1)

        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(2)
        right.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        self.percent = QLabel("")
        self.percent.setObjectName("Value")
        self.percent.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.percent.setFixedWidth(44)
        right.addWidget(self.percent)

        buttons = QHBoxLayout()
        buttons.setContentsMargins(0, 0, 0, 0)
        buttons.setSpacing(2)
        buttons.setAlignment(Qt.AlignRight)
        self.open_btn = icon_button("open", COLORS["text_dim"], 15, 28, "Open file")
        self.open_btn.hide()
        self.action_btn = icon_button("x", COLORS["text_dim"], 15, 28, "Cancel")
        buttons.addWidget(self.open_btn)
        buttons.addWidget(self.action_btn)
        right.addLayout(buttons)

        layout.addLayout(right, 0)

        self.action_btn.clicked.connect(self._on_action)
        self.open_btn.clicked.connect(self._open_file)

        if meta:
            self.set_meta(meta)

    # -- state updates -----------------------------------------------------
    def set_meta(self, meta: dict) -> None:
        title = meta.get("title") or "Untitled"
        self.title.setText(title)
        self.thumb.set_url(meta.get("thumbnail") or "")
        duration = fmt_duration(meta.get("duration"))
        if duration:
            self.chip.setText(duration)
            self.chip.show()
        if self._state == "queued":
            uploader = meta.get("uploader") or ""
            self.status.setText(uploader or "Ready to download")

    def set_progress(self, percent: int, stage: str, detail: str) -> None:
        if self._state in ("done", "error", "cancelled"):
            return
        self._state = "running"
        self.bar.show()
        self.bar.set_color(COLORS["accent"])
        self.bar.set_value(percent)
        self.percent.setText(f"{percent}%" if percent < 100 else "")
        if stage == "downloading":
            self.status.setText(detail or "Downloading audio…")
        elif stage == "converting":
            self.status.setText(detail or "Converting audio…")
        elif stage == "tagging":
            self.status.setText(detail or "Writing tags…")
        elif stage == "preparing":
            self.status.setText(detail or "Reading video details…")
        else:
            self.status.setText(detail or "Working…")

    def set_done(self, info: dict) -> None:
        self._state = "done"
        self._path = info.get("path") or ""
        skipped = bool(info.get("skipped"))
        size = fmt_size(info.get("size") or 0)
        self.bar.show()
        self.bar.set_color(COLORS["success"])
        self.bar.set_value(100)
        self.percent.setText("")
        self.status.setText(
            ("Already in your library" if skipped else "Saved") + (f" · {size}" if size else "")
        )
        self.open_btn.show()
        self.action_btn.setEnabled(True)
        self.action_btn.setIcon(icons.icon("trash", COLORS["text_dim"], 15))
        self.action_btn.setToolTip("Remove from list")

    def set_error(self, message: str) -> None:
        self._state = "error"
        self.bar.show()
        self.bar.set_color(COLORS["danger"])
        self.bar.set_value(100)
        self.percent.setText("")
        self.status.setText(message)
        self.status.setToolTip(message)
        self.action_btn.setEnabled(True)
        self.action_btn.setIcon(icons.icon("trash", COLORS["text_dim"], 15))
        self.action_btn.setToolTip("Remove from list")

    def set_cancelled(self) -> None:
        self._state = "cancelled"
        self.status.setText("Cancelled")
        self.bar.hide()
        self.percent.setText("")
        self.action_btn.setEnabled(True)
        self.action_btn.setIcon(icons.icon("trash", COLORS["text_dim"], 15))
        self.action_btn.setToolTip("Remove from list")

    @property
    def state(self) -> str:
        return self._state

    # -- actions -----------------------------------------------------------
    def _on_action(self) -> None:
        if self._state in ("queued", "running"):
            self._state = "cancelling"
            self.status.setText("Cancelling…")
            self.action_btn.setEnabled(False)
            self.cancel_requested.emit()
        else:
            self.remove_requested.emit(self)

    def _open_file(self) -> None:
        if self._path and Path(self._path).exists():
            try:
                os.startfile(self._path)  # noqa: S606 - Windows shell open
            except Exception:
                pass
