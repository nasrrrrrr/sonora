"""Main window: frameless shell, sidebar navigation, drag & drop."""

from __future__ import annotations

import ctypes
import os
from pathlib import Path

from PyQt5.QtCore import QByteArray, QEvent, QSize, Qt, QTimer
from PyQt5.QtGui import QKeySequence
from PyQt5.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QShortcut,
    QSizeGrip,
    QStackedWidget,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from ..core.downloader import DownloadManager
from ..core.paths import APP_NAME, APP_VERSION, find_ffmpeg
from ..core.util import extract_urls, is_supported_url
from . import icons
from .surface import RootSurface
from .pages import ConvertPage, LibraryPage, SearchPage, SettingsPage
from .theme import COLORS
from .widgets import Card, TitleBar, Toast

NAV_ITEMS = (
    ("wave", "Convert"),
    ("search", "Discover"),
    ("library", "Library"),
    ("sliders", "Settings"),
)


class MainWindow(QMainWindow):
    def __init__(self, config) -> None:
        super().__init__()
        self.config = config
        self.manager = DownloadManager(config, self)
        self._tray: QSystemTrayIcon | None = None

        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(icons.app_icon())
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint)
        self.setMinimumSize(1000, 660)
        self.resize(1160, 780)
        self.setAcceptDrops(True)

        self._build_ui()
        self._install_shortcuts()
        self._restore_geometry()
        self.refresh_engine_status()
        QTimer.singleShot(1600, self._check_updates_on_start)

    def _check_updates_on_start(self) -> None:
        if self.config.settings.check_updates:
            self.settings_page.check_for_updates()

    # -- construction ------------------------------------------------------
    def _build_ui(self) -> None:
        root = RootSurface()
        root.setObjectName("Root")
        self.setCentralWidget(root)

        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.titlebar = TitleBar(self)
        outer.addWidget(self.titlebar)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        body.addWidget(self._build_sidebar())

        self.pages = QStackedWidget()
        self.convert_page = ConvertPage(self)
        self.search_page = SearchPage(self)
        self.library_page = LibraryPage(self)
        self.settings_page = SettingsPage(self)
        self.pages.addWidget(self.convert_page)
        self.pages.addWidget(self.search_page)
        self.pages.addWidget(self.library_page)
        self.pages.addWidget(self.settings_page)
        body.addWidget(self.pages, 1)

        outer.addLayout(body, 1)

        self.toast = Toast(root)
        self.grip = QSizeGrip(root)
        self.grip.setFixedSize(16, 16)

        self.settings_page.changed.connect(self._on_settings_changed)
        self._refresh_nav()

    def _build_sidebar(self) -> QFrame:
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(228)

        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(14, 20, 14, 14)
        layout.setSpacing(4)

        self.nav_buttons: list[QPushButton] = []
        for index, (icon_name, text) in enumerate(NAV_ITEMS):
            button = QPushButton(text)
            button.setObjectName("Nav")
            button.setCheckable(True)
            button.setFixedHeight(42)
            button.setCursor(Qt.PointingHandCursor)
            button.setIcon(icons.icon(icon_name, COLORS["text_dim"], 17))
            button.setIconSize(QSize(17, 17))
            button.clicked.connect(lambda _checked=False, page=index: self.set_page(page))
            layout.addWidget(button)
            self.nav_buttons.append(button)

        layout.addStretch(1)

        status = Card(soft=True)
        status.setFixedHeight(54)
        status_layout = QHBoxLayout(status)
        status_layout.setContentsMargins(12, 8, 12, 8)
        status_layout.setSpacing(8)
        self.engine_dot = QLabel("●")
        self.engine_dot.setStyleSheet(f"color: {COLORS['success']}; font-size: 9px;")
        self.engine_label = QLabel("Engine ready")
        self.engine_label.setObjectName("Dim")
        status_layout.addWidget(self.engine_dot)
        status_layout.addWidget(self.engine_label, 1)
        self.engine_card = status
        status.setCursor(Qt.PointingHandCursor)
        status.clicked.connect(lambda: self.set_page(3))
        layout.addWidget(status)

        version = QLabel(f"v{APP_VERSION}")
        version.setObjectName("Dim")
        version.setAlignment(Qt.AlignCenter)
        layout.addSpacing(4)
        layout.addWidget(version)
        return sidebar

    # -- navigation --------------------------------------------------------
    def set_page(self, index: int) -> None:
        index = max(0, min(len(NAV_ITEMS) - 1, index))
        if index == 1:
            self.search_page.field.setFocus()
        elif index == 2:
            self.library_page.refresh()
        elif index == 3:
            self.settings_page.refresh_controls()
        self.pages.setCurrentIndex(index)
        self._refresh_nav()

    def _refresh_nav(self) -> None:
        current = self.pages.currentIndex()
        for index, button in enumerate(self.nav_buttons):
            button.setChecked(index == current)

    def _on_settings_changed(self) -> None:
        self.convert_page.refresh_settings()
        self.manager.refresh()
        self.refresh_engine_status()

    # -- status ------------------------------------------------------------
    def refresh_engine_status(self) -> None:
        directory = find_ffmpeg(self.config.settings.ffmpeg_path)
        if directory:
            self.engine_dot.setStyleSheet(f"color: {COLORS['success']}; font-size: 9px;")
            self.engine_label.setText("Engine ready")
            self.engine_label.setToolTip(directory)
            self.engine_card.setToolTip(directory)
        else:
            self.engine_dot.setStyleSheet(f"color: {COLORS['danger']}; font-size: 9px;")
            self.engine_label.setText("FFmpeg missing")
            self.engine_label.setToolTip("Open Settings to locate ffmpeg.exe")
            self.engine_card.setToolTip("Open Settings to locate ffmpeg.exe")

    # -- feedback ----------------------------------------------------------
    def show_toast(self, text: str, kind: str = "info") -> None:
        self.toast.show_message(text, kind)

    def notify(self, title: str, body: str) -> None:
        if not self.config.settings.notify:
            return
        try:
            if self._tray is None:
                self._tray = QSystemTrayIcon(self.windowIcon(), self)
                menu = QMenu()
                menu.addAction("Open Sonora", self._restore_window)
                menu.addAction("Quit", self.close)
                self._tray.setContextMenu(menu)
                self._tray.setToolTip(APP_NAME)
                self._tray.show()
            self._tray.showMessage(title, body, QSystemTrayIcon.Information, 4000)
        except Exception:
            pass

    def _restore_window(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def open_folder(self, folder: str) -> None:
        if not folder:
            return
        try:
            Path(folder).mkdir(parents=True, exist_ok=True)
            os.startfile(str(folder))  # noqa: S606 - Windows shell open
        except Exception:
            self.show_toast("Couldn't open that folder", "error")

    def open_path(self, path: str) -> None:
        try:
            os.startfile(str(path))  # noqa: S606 - Windows shell open
        except Exception:
            self.show_toast("Couldn't open that file", "error")

    # -- window chrome -----------------------------------------------------
    def _install_shortcuts(self) -> None:
        bindings = (
            ("Ctrl+V", self.convert_page.paste_clipboard),
            ("Ctrl+O", self.convert_page._choose_folder),
            ("Ctrl+Return", self.convert_page._on_convert),
            ("Ctrl+1", lambda: self.set_page(0)),
            ("Ctrl+2", lambda: self.set_page(1)),
            ("Ctrl+3", lambda: self.set_page(2)),
            ("Ctrl+4", lambda: self.set_page(3)),
            ("Ctrl+F", self._focus_search),
        )
        self._shortcuts = []
        for sequence, slot in bindings:
            shortcut = QShortcut(QKeySequence(sequence), self)
            shortcut.activated.connect(slot)
            self._shortcuts.append(shortcut)

    def _focus_search(self) -> None:
        self.set_page(1)
        self.search_page.field.setFocus()
        self.search_page.field.selectAll()

    def showEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().showEvent(event)
        self._apply_rounded_corners()

    def changeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().changeEvent(event)
        if event.type() == QEvent.WindowStateChange:
            self.titlebar.sync_maximize(self.isMaximized())
            self._apply_rounded_corners()

    def _apply_rounded_corners(self) -> None:
        try:
            hwnd = int(self.winId())
            preference = 1 if self.isMaximized() else 2  # DWMWCP_DONOTROUND / DWMWCP_ROUND
            value = ctypes.c_int(preference)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(value), ctypes.sizeof(value))
        except Exception:
            pass

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().resizeEvent(event)
        if hasattr(self, "grip"):
            self.grip.move(self.width() - 18, self.height() - 18)
            self.grip.raise_()
        if hasattr(self, "toast"):
            self.toast.reposition()

    def _restore_geometry(self) -> None:
        restored = False
        if self.config.geometry:
            try:
                restored = self.restoreGeometry(QByteArray.fromBase64(self.config.geometry.encode("ascii")))
            except Exception:
                restored = False
        if restored:
            screen = QApplication.primaryScreen().availableGeometry()
            if not screen.intersects(self.frameGeometry()):
                self._centre()
            return
        self._centre()

    def _centre(self) -> None:
        screen = QApplication.primaryScreen().availableGeometry()
        self.move(
            screen.center().x() - self.width() // 2,
            screen.center().y() - self.height() // 2,
        )

    # -- drag & drop -------------------------------------------------------
    def dragEnterEvent(self, event) -> None:  # noqa: N802 - Qt naming
        mime = event.mimeData()
        if mime.hasUrls() or mime.hasText():
            event.acceptProposedAction()

    def dragMoveEvent(self, event) -> None:  # noqa: N802 - Qt naming
        event.acceptProposedAction()

    def dropEvent(self, event) -> None:  # noqa: N802 - Qt naming
        mime = event.mimeData()
        text = ""
        if mime.hasUrls():
            text = "\n".join(url.toString() for url in mime.urls())
        if not text and mime.hasText():
            text = mime.text()

        urls = [url for url in extract_urls(text) if is_supported_url(url)]
        if not urls:
            self.show_toast("Only YouTube links are supported", "warn")
            return
        event.acceptProposedAction()
        self.convert_page.add_urls(urls)

    # -- lifecycle ---------------------------------------------------------
    def closeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        busy = self.manager.active_count + self.manager.pending_count
        if busy:
            answer = QMessageBox.question(
                self,
                "Downloads in progress",
                f"{busy} download{'s are' if busy != 1 else ' is'} still running. Quit anyway?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                event.ignore()
                return
            self.manager.cancel_all()

        try:
            self.config.geometry = bytes(self.saveGeometry().toBase64()).decode("ascii")
            self.config.save()
        except Exception:
            pass

        if self._tray is not None:
            self._tray.hide()
        super().closeEvent(event)
