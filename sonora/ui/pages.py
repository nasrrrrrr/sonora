"""The three main pages of the app."""

from __future__ import annotations

import copy
import os
import time
from datetime import datetime
from pathlib import Path

from PyQt5.QtCore import QProcess, Qt, QTimer, QUrl, pyqtSignal
from PyQt5.QtGui import QDesktopServices
from PyQt5.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..core import updater
from ..core.config import AUDIO_FORMATS, FILENAME_LABELS, QUALITY_PRESETS
from ..core.downloader import DownloadJob, ProbeWorker
from ..core.paths import APP_VERSION, find_ffmpeg
from ..core.search import SEARCH_LIMIT, SearchWorker
from ..core.util import (
    elide,
    extract_urls,
    fmt_duration,
    fmt_size,
    fmt_views,
    is_supported_url,
    short_path,
)
from . import icons
from .theme import COLORS
from .widgets import (
    Card,
    ElidedLabel,
    QueueRow,
    SegmentedControl,
    Stepper,
    Thumbnail,
    ToggleSwitch,
    divider,
    ghost_button,
    icon_button,
)


def _clear_layout(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget is not None:
            widget.setParent(None)
            widget.deleteLater()


# --------------------------------------------------------------------------- #
# Convert
# --------------------------------------------------------------------------- #
class ConvertPage(QWidget):
    def __init__(self, win) -> None:
        super().__init__()
        self.setObjectName("ConvertPage")
        self.setAttribute(Qt.WA_StyledBackground, True)

        self.win = win
        self.cfg = win.config
        self.manager = win.manager
        self.rows: list[QueueRow] = []
        self._probe_info: dict | None = None
        self._probe_url = ""
        self._probe_seq = 0
        self._probes: list[ProbeWorker] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(36, 26, 36, 18)
        root.setSpacing(16)

        root.addLayout(self._build_header())
        self.warn = self._build_ffmpeg_banner()
        root.addWidget(self.warn)
        self.update_banner = self._build_update_banner()
        root.addWidget(self.update_banner)
        root.addWidget(self._build_input())
        self.preview = self._build_preview()
        root.addWidget(self.preview)
        root.addLayout(self._build_queue_header())

        self.queue_stack = QStackedWidget()
        self.queue_stack.addWidget(self._build_empty_state())
        self.queue_stack.addWidget(self._build_queue_list())
        root.addWidget(self.queue_stack, 1)

        root.addWidget(self._build_destination())

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(700)
        self._debounce.timeout.connect(self._start_probe)

        self.refresh_settings()

    # -- construction ------------------------------------------------------
    def _build_header(self):
        row = QHBoxLayout()
        row.setSpacing(12)
        column = QVBoxLayout()
        column.setSpacing(4)
        title = QLabel("Convert")
        title.setObjectName("H1")
        subtitle = QLabel("Paste a YouTube link to convert it to audio.")
        subtitle.setObjectName("Muted")
        column.addWidget(title)
        column.addWidget(subtitle)
        row.addLayout(column)
        row.addStretch(1)

        self.badge = QPushButton("MP3 · 320 kbps")
        self.badge.setObjectName("ChipBtn")
        self.badge.setCursor(Qt.PointingHandCursor)
        self.badge.setToolTip("Audio format and bitrate")
        self.badge.clicked.connect(lambda: self.win.set_page(3))
        row.addWidget(self.badge, 0, Qt.AlignVCenter)
        return row

    def _build_ffmpeg_banner(self) -> QFrame:
        banner = QFrame()
        banner.setObjectName("WarnCard")
        layout = QHBoxLayout(banner)
        layout.setContentsMargins(14, 10, 12, 10)
        layout.setSpacing(10)

        glyph = QLabel()
        glyph.setPixmap(icons.pixmap("warn", COLORS["warn"], 16))
        message = QLabel("FFmpeg wasn't found. MP3 conversion needs it.")
        message.setObjectName("Muted")
        locate = ghost_button("Locate FFmpeg")
        locate.clicked.connect(self._locate_ffmpeg)

        layout.addWidget(glyph)
        layout.addWidget(message, 1)
        layout.addWidget(locate)
        banner.hide()
        return banner

    def _build_update_banner(self) -> QFrame:
        banner = QFrame()
        banner.setObjectName("UpdateCard")
        layout = QHBoxLayout(banner)
        layout.setContentsMargins(14, 10, 8, 10)
        layout.setSpacing(10)

        glyph = QLabel()
        glyph.setPixmap(icons.pixmap("download", COLORS["accent"], 16))
        self.update_text = QLabel("")
        self.update_text.setObjectName("Muted")

        self.update_btn = QPushButton("Get update")
        self.update_btn.setObjectName("PrimarySmall")
        self.update_btn.setCursor(Qt.PointingHandCursor)
        self.update_btn.clicked.connect(self._open_update)

        dismiss = icon_button("close", COLORS["muted"], 14, 28, "Dismiss")
        dismiss.clicked.connect(self.dismiss_update)

        layout.addWidget(glyph)
        layout.addWidget(self.update_text, 1)
        layout.addWidget(self.update_btn, 0, Qt.AlignVCenter)
        layout.addWidget(dismiss, 0, Qt.AlignVCenter)
        banner.hide()
        return banner

    # -- update banner -----------------------------------------------------
    def offer_update(self, release: updater.Release) -> None:
        """Surface a new release above the input, until the user dismisses it."""
        self.update_text.setText(
            f"Sonora {release.version} is available. You have {APP_VERSION}."
        )
        self.update_banner.show()

    def dismiss_update(self) -> None:
        self.update_banner.hide()

    def _open_update(self) -> None:
        self.win.set_page(3)
        self.win.settings_page.start_update()

    def _build_input(self) -> Card:
        card = Card()
        box = QVBoxLayout(card)
        box.setContentsMargins(16, 14, 16, 12)
        box.setSpacing(9)

        row = QHBoxLayout()
        row.setSpacing(10)

        self.url_input = QLineEdit()
        self.url_input.setObjectName("UrlInput")
        self.url_input.setFixedHeight(48)
        self.url_input.setPlaceholderText("Paste a YouTube link or playlist")
        self.url_input.addAction(icons.icon("link", COLORS["muted"], 17), QLineEdit.LeadingPosition)
        self.url_input.textChanged.connect(self._on_text_changed)
        self.url_input.returnPressed.connect(self._on_convert)

        paste = icon_button("paste", COLORS["text_dim"], 18, 44, "Paste from clipboard (Ctrl+V)")
        paste.clicked.connect(self.paste_clipboard)

        self.convert_btn = QPushButton("Convert")
        self.convert_btn.setObjectName("Primary")
        self.convert_btn.setFixedHeight(48)
        self.convert_btn.setMinimumWidth(136)
        self.convert_btn.setCursor(Qt.PointingHandCursor)
        self.convert_btn.clicked.connect(self._on_convert)

        row.addWidget(self.url_input, 1)
        row.addWidget(paste, 0, Qt.AlignVCenter)
        row.addWidget(self.convert_btn, 0, Qt.AlignVCenter)
        box.addLayout(row)

        hint = QLabel("Drop links anywhere. Playlists become separate tracks.")
        hint.setObjectName("Dim")
        box.addWidget(hint)
        return card

    def _build_preview(self) -> Card:
        card = Card()
        layout = QHBoxLayout(card)
        layout.setContentsMargins(14, 14, 16, 14)
        layout.setSpacing(14)

        self.preview_thumb = Thumbnail(168, 94, radius=10)
        layout.addWidget(self.preview_thumb, 0, Qt.AlignTop)

        middle = QVBoxLayout()
        middle.setSpacing(5)
        self.preview_title = ElidedLabel("", Qt.ElideRight)
        self.preview_title.setObjectName("H2")
        self.preview_meta = ElidedLabel("", Qt.ElideRight)
        self.preview_meta.setObjectName("Muted")
        middle.addWidget(self.preview_title)
        middle.addWidget(self.preview_meta)

        chips = QHBoxLayout()
        chips.setSpacing(6)
        self.preview_duration = QLabel("")
        self.preview_duration.setObjectName("Chip")
        self.preview_kind = QLabel("Video")
        self.preview_kind.setObjectName("Chip")
        self.preview_hint = QLabel("Press Enter to add")
        self.preview_hint.setObjectName("Dim")
        chips.addWidget(self.preview_duration)
        chips.addWidget(self.preview_kind)
        chips.addStretch(1)
        chips.addWidget(self.preview_hint)
        middle.addLayout(chips)

        layout.addLayout(middle, 1)
        card.hide()
        return card

    def _build_queue_header(self):
        row = QHBoxLayout()
        row.setSpacing(8)
        label = QLabel("Queue")
        label.setObjectName("H2")
        self.count_chip = QLabel("0")
        self.count_chip.setObjectName("Chip")
        self.clear_btn = ghost_button("Clear finished")
        self.clear_btn.clicked.connect(self._clear_finished)
        self.clear_btn.hide()

        row.addWidget(label)
        row.addWidget(self.count_chip, 0, Qt.AlignVCenter)
        row.addStretch(1)
        row.addWidget(self.clear_btn)
        return row

    def _build_empty_state(self) -> QWidget:
        host = QWidget()
        layout = QVBoxLayout(host)
        layout.setContentsMargins(0, 20, 0, 20)
        layout.setSpacing(4)
        layout.addStretch(1)

        glyph = QLabel()
        glyph.setPixmap(icons.pixmap("wave", "#242424", 44))
        glyph.setAlignment(Qt.AlignCenter)
        title = QLabel("Nothing queued")
        title.setObjectName("H3")
        title.setAlignment(Qt.AlignCenter)
        hint = QLabel("Paste a link above or drop one anywhere.")
        hint.setObjectName("Dim")
        hint.setAlignment(Qt.AlignCenter)

        layout.addWidget(glyph)
        layout.addSpacing(6)
        layout.addWidget(title)
        layout.addWidget(hint)
        layout.addStretch(1)
        return host

    def _build_queue_list(self) -> QScrollArea:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        host = QWidget()
        self.queue_layout = QVBoxLayout(host)
        self.queue_layout.setContentsMargins(0, 0, 8, 0)
        self.queue_layout.setSpacing(8)
        self.queue_layout.addStretch(1)
        scroll.setWidget(host)
        return scroll

    def _build_destination(self) -> Card:
        card = Card(soft=True)
        layout = QHBoxLayout(card)
        layout.setContentsMargins(14, 8, 10, 8)
        layout.setSpacing(10)

        glyph = QLabel()
        glyph.setPixmap(icons.pixmap("folder", COLORS["muted"], 16))
        caption = QLabel("Save to")
        caption.setObjectName("Dim")
        self.dest_label = ElidedLabel("", Qt.ElideMiddle)
        self.dest_label.setObjectName("Path")

        change = ghost_button("Change", "Choose a different folder (Ctrl+O)")
        change.clicked.connect(self._choose_folder)
        reveal = ghost_button("Open folder")
        reveal.clicked.connect(self._open_output)

        layout.addWidget(glyph)
        layout.addWidget(caption)
        layout.addWidget(self.dest_label, 1)
        layout.addWidget(change)
        layout.addWidget(reveal)
        return card

    # -- probing -----------------------------------------------------------
    def _on_text_changed(self, text: str) -> None:
        if not text.strip():
            self._probe_seq += 1
            self._hide_preview()
            self.convert_btn.setText("Convert")
            return
        self._debounce.start()

    def _start_probe(self) -> None:
        urls = extract_urls(self.url_input.text())
        if not urls or not is_supported_url(urls[0]):
            self._hide_preview()
            return

        url = urls[0]
        self._probe_seq += 1
        sequence = self._probe_seq
        self._probe_info = None
        self._probe_url = url

        self.preview_title.setText("Fetching details…")
        self.preview_meta.setText(url)
        self.preview_duration.hide()
        self.preview_kind.setText("…")
        self.preview_kind.show()
        self.preview_hint.setText("Press Enter to add")
        self.preview_thumb.clear()
        self.preview.show()

        worker = ProbeWorker(url)
        worker.result.connect(lambda info, seq=sequence: self._on_probe_result(info, seq))
        worker.failed.connect(lambda message, seq=sequence: self._on_probe_failed(message, seq))
        self._probes.append(worker)
        self._probes = self._probes[-4:]
        worker.start()

    def _on_probe_result(self, info: dict, sequence: int) -> None:
        if sequence != self._probe_seq:
            return
        self._probe_info = info
        self.preview_title.setText(info.get("title") or "Untitled")
        self.preview_thumb.set_url(info.get("thumbnail") or "")

        if info.get("kind") == "playlist":
            count = int(info.get("count") or 0)
            self.preview_meta.setText(f"Playlist · {info.get('uploader') or 'YouTube'}")
            self.preview_duration.hide()
            self.preview_kind.setText(f"{count} track{'s' if count != 1 else ''}")
            self.preview_kind.show()
            self.preview_hint.setText("All tracks will be queued")
            self.convert_btn.setText(f"Add {count} track{'s' if count != 1 else ''}")
        else:
            self.preview_meta.setText(info.get("uploader") or "YouTube")
            duration = fmt_duration(info.get("duration"))
            self.preview_duration.setText(duration)
            self.preview_duration.setVisible(bool(duration))
            self.preview_kind.setText("Live" if info.get("is_live") else "Video")
            self.preview_kind.show()
            self.preview_hint.setText("Press Enter to add")
            self.convert_btn.setText("Convert")

    def _on_probe_failed(self, message: str, sequence: int) -> None:
        if sequence != self._probe_seq:
            return
        self._probe_info = None
        self.preview_title.setText("Couldn't read that link")
        self.preview_meta.setText(message)
        self.preview_duration.hide()
        self.preview_kind.hide()
        self.preview_hint.setText("")
        self.convert_btn.setText("Convert")

    def _hide_preview(self) -> None:
        self._probe_info = None
        self.preview.hide()
        self.preview_thumb.clear()

    # -- queueing ----------------------------------------------------------
    def _on_convert(self) -> None:
        urls = extract_urls(self.url_input.text())
        if not urls:
            self.win.show_toast("Paste a YouTube link first", "warn")
            self.url_input.setFocus()
            return
        if len(urls) > 1:
            self._enqueue_many([{"url": url} for url in urls])
            self._reset_input()
            return

        info = self._probe_info if (self._probe_info and self._probe_url == urls[0]) else None
        if info and info.get("kind") == "playlist":
            self._enqueue_many(info.get("entries") or [])
        elif info and info.get("kind") == "video":
            self._enqueue(info.get("url") or urls[0], info)
        else:
            self._enqueue(urls[0])
        self._reset_input()

    def _enqueue_many(self, entries: list[dict]) -> None:
        entries = [entry for entry in entries if entry.get("url")]
        if not entries:
            self.win.show_toast("Nothing to add from that link", "warn")
            return
        for entry in entries:
            self._enqueue(entry["url"], entry)
        self.win.show_toast(
            f"Added {len(entries)} track{'s' if len(entries) != 1 else ''} to the queue", "success"
        )

    def _enqueue(self, url: str, meta: dict | None = None) -> QueueRow:
        job = DownloadJob(url, copy.deepcopy(self.cfg.settings))
        row = QueueRow(url, meta)

        row.cancel_requested.connect(lambda current=job, widget=row: self._cancel_job(current, widget))
        row.remove_requested.connect(self._remove_row)
        job.started.connect(row.set_meta)
        job.progress.connect(row.set_progress)
        job.finished.connect(lambda info, current=row: self._on_finished(current, info))
        job.failed.connect(lambda message, current=row: self._on_failed(current, message))
        job.cancelled.connect(lambda current=row: self._on_cancelled(current))

        self.rows.insert(0, row)
        self.queue_layout.insertWidget(0, row)
        self.manager.submit(job)
        self._sync_queue()
        return row

    def _on_finished(self, row: QueueRow, info: dict) -> None:
        row.set_done(info)
        meta = info.get("meta") or {}
        title = meta.get("title") or "Untitled"
        path = info.get("path") or ""
        record = {
            "title": title,
            "uploader": meta.get("uploader") or "",
            "duration": meta.get("duration"),
            "thumbnail": meta.get("thumbnail") or "",
            "url": meta.get("url") or "",
            "path": path,
            "size": info.get("size") or 0,
            "ts": int(time.time()),
        }
        self.cfg.add_history(record)
        self.win.library_page.refresh()
        self._sync_queue()

        skipped = bool(info.get("skipped"))
        self.win.show_toast(
            ("Already saved · " if skipped else "Saved · ") + elide(title, 44),
            "info" if skipped else "success",
        )
        self.win.notify("Sonora", ("Already saved: " if skipped else "Saved: ") + title)
        if self.cfg.settings.auto_open and not skipped and path:
            self.win.open_folder(str(Path(path).parent))

    def _cancel_job(self, job: DownloadJob, row: QueueRow) -> None:
        if self.manager.discard(job):
            row.set_cancelled()
        else:
            job.cancel()

    def _on_failed(self, row: QueueRow, message: str) -> None:
        row.set_error(message)
        self._sync_queue()
        self.win.show_toast(elide(message, 70), "error")
        self.win.notify("Conversion failed", message)

    def _on_cancelled(self, row: QueueRow) -> None:
        row.set_cancelled()
        self._sync_queue()

    def _remove_row(self, row: QueueRow) -> None:
        if row in self.rows:
            self.rows.remove(row)
        self.queue_layout.removeWidget(row)
        row.setParent(None)
        row.deleteLater()
        self._sync_queue()

    def _clear_finished(self) -> None:
        for row in list(self.rows):
            if row.state in ("done", "error", "cancelled"):
                self._remove_row(row)

    def _sync_queue(self) -> None:
        count = len(self.rows)
        self.count_chip.setText(str(count))
        self.count_chip.setVisible(count > 0)
        self.queue_stack.setCurrentIndex(1 if count else 0)
        self.clear_btn.setVisible(any(row.state in ("done", "error", "cancelled") for row in self.rows))

    def _reset_input(self) -> None:
        self._debounce.stop()
        self._probe_seq += 1
        self.url_input.clear()
        self._hide_preview()
        self.convert_btn.setText("Convert")
        self.url_input.setFocus()

    # -- input helpers -----------------------------------------------------
    def paste_clipboard(self) -> None:
        text = QApplication.clipboard().text() or ""
        urls = extract_urls(text)
        if not urls:
            self.win.show_toast("Clipboard doesn't contain a link", "warn")
            return
        self.set_page_focus()
        self.url_input.setText(urls[0])
        self.url_input.setFocus()
        self._start_probe()

    def add_urls(self, urls: list[str]) -> None:
        urls = [url for url in urls if url]
        if not urls:
            return
        if len(urls) == 1:
            self.win.set_page(0)
            self.url_input.setText(urls[0])
            self.url_input.setFocus()
            self._start_probe()
        else:
            self.win.set_page(0)
            self._enqueue_many([{"url": url} for url in urls])

    def set_page_focus(self) -> None:
        self.win.set_page(0)

    def _choose_folder(self) -> None:
        start = self.cfg.settings.output_dir or str(Path.home())
        folder = QFileDialog.getExistingDirectory(self, "Choose where to save audio", start)
        if not folder:
            return
        self.cfg.settings.output_dir = folder
        self.cfg.save()
        self.refresh_settings()
        self.win.settings_page.refresh_controls()
        self.win.show_toast("Save location updated", "success")

    def _open_output(self) -> None:
        self.win.open_folder(self.cfg.settings.output_dir)

    def _locate_ffmpeg(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select ffmpeg.exe", str(Path.home()), "FFmpeg (ffmpeg.exe);;All files (*.*)"
        )
        if not path:
            return
        self.cfg.settings.ffmpeg_path = path
        self.cfg.save()
        self.refresh_settings()
        self.win.settings_page.refresh_controls()
        self.win.refresh_engine_status()

    def refresh_settings(self) -> None:
        settings = self.cfg.settings
        if settings.audio_format == "mp3":
            quality = "Best" if settings.quality == "0" else f"{settings.quality} kbps"
            self.badge.setText(f"MP3 · {quality}")
        else:
            self.badge.setText(settings.audio_format.upper())
        self.dest_label.setText(short_path(settings.output_dir, 62))
        self.dest_label.setToolTip(settings.output_dir)
        self.warn.setVisible(not bool(find_ffmpeg(settings.ffmpeg_path)))


# --------------------------------------------------------------------------- #
# Discover - YouTube search
# --------------------------------------------------------------------------- #
SUGGESTIONS = ("lofi hip hop", "Fred again..", "synthwave 80s", "jazz café")


class SearchPage(QWidget):
    """Search YouTube and grab links without leaving the app."""

    def __init__(self, win) -> None:
        super().__init__()
        self.setObjectName("PlainPage")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.win = win
        self.cfg = win.config
        self._seq = 0
        self._workers: list[SearchWorker] = []
        self._results: list[dict] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(36, 26, 36, 18)
        root.setSpacing(16)

        root.addLayout(self._build_header())
        root.addWidget(self._build_search())

        self.status = QLabel("Search, then copy a link or send it to Convert.")
        self.status.setObjectName("Dim")
        root.addWidget(self.status)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_idle())
        self.stack.addWidget(self._build_list())
        root.addWidget(self.stack, 1)

    # -- construction ------------------------------------------------------
    def _build_header(self):
        row = QHBoxLayout()
        row.setSpacing(12)
        column = QVBoxLayout()
        column.setSpacing(4)
        title = QLabel("Discover")
        title.setObjectName("H1")
        subtitle = QLabel("Find a track and send it straight to Convert.")
        subtitle.setObjectName("Muted")
        column.addWidget(title)
        column.addWidget(subtitle)
        row.addLayout(column)
        row.addStretch(1)

        badge = QLabel("YouTube search")
        badge.setObjectName("ChipAccent")
        row.addWidget(badge, 0, Qt.AlignVCenter)
        return row

    def _build_search(self) -> Card:
        card = Card()
        box = QHBoxLayout(card)
        box.setContentsMargins(16, 14, 16, 14)
        box.setSpacing(10)

        self.field = QLineEdit()
        self.field.setObjectName("SearchInput")
        self.field.setFixedHeight(48)
        self.field.setPlaceholderText("Search songs, artists, mixes")
        self.field.addAction(icons.icon("search", COLORS["muted"], 17), QLineEdit.LeadingPosition)
        self.field.returnPressed.connect(self.run_search)

        self.btn = QPushButton("Search")
        self.btn.setObjectName("Primary")
        self.btn.setFixedHeight(48)
        self.btn.setMinimumWidth(118)
        self.btn.setCursor(Qt.PointingHandCursor)
        self.btn.clicked.connect(self.run_search)

        box.addWidget(self.field, 1)
        box.addWidget(self.btn, 0, Qt.AlignVCenter)
        return card

    def _build_idle(self) -> QWidget:
        host = QWidget()
        layout = QVBoxLayout(host)
        layout.setContentsMargins(0, 10, 0, 10)
        layout.setSpacing(6)
        layout.addStretch(1)

        glyph = QLabel()
        glyph.setPixmap(icons.pixmap("search", "#242424", 46))
        glyph.setAlignment(Qt.AlignCenter)
        self.idle_title = QLabel("Find something to keep")
        self.idle_title.setObjectName("H3")
        self.idle_title.setAlignment(Qt.AlignCenter)
        self.idle_hint = QLabel("Type a song or artist to start.")
        self.idle_hint.setObjectName("Dim")
        self.idle_hint.setAlignment(Qt.AlignCenter)
        self.idle_hint.setWordWrap(True)

        layout.addWidget(glyph)
        layout.addSpacing(4)
        layout.addWidget(self.idle_title)
        layout.addWidget(self.idle_hint)

        chips = QHBoxLayout()
        chips.setSpacing(8)
        chips.addStretch(1)
        for text in SUGGESTIONS:
            chip = ghost_button(text)
            chip.clicked.connect(lambda _checked=False, value=text: self._run_suggestion(value))
            chips.addWidget(chip)
        chips.addStretch(1)

        layout.addSpacing(10)
        layout.addLayout(chips)
        layout.addStretch(1)
        return host

    def _build_list(self) -> QScrollArea:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        host = QWidget()
        self.list_layout = QVBoxLayout(host)
        self.list_layout.setContentsMargins(0, 0, 8, 0)
        self.list_layout.setSpacing(8)
        scroll.setWidget(host)
        return scroll

    # -- searching ---------------------------------------------------------
    def _run_suggestion(self, value: str) -> None:
        self.field.setText(value)
        self.run_search()

    def run_search(self) -> None:
        text = self.field.text().strip()
        if not text:
            self.field.setFocus()
            return

        urls = extract_urls(text)
        if urls and is_supported_url(urls[0]):
            self.win.convert_page.add_urls(urls[:1])
            self.win.show_toast("Link opened in Convert", "info")
            return

        self._seq += 1
        sequence = self._seq
        self._results = []
        self.status.setText(f"Searching for \"{elide(text, 46)}\"")
        self.idle_title.setText("Searching YouTube…")
        self.idle_hint.setText("This usually takes a couple of seconds.")
        self.stack.setCurrentIndex(0)
        self.btn.setEnabled(False)

        worker = SearchWorker(text, SEARCH_LIMIT)
        worker.finished.connect(lambda _query, results, seq=sequence: self._on_results(results, seq))
        worker.failed.connect(lambda _query, message, seq=sequence: self._on_error(message, seq))
        self._workers.append(worker)
        self._workers = self._workers[-3:]
        worker.start()

    def _on_results(self, results: list[dict], sequence: int) -> None:
        if sequence != self._seq:
            return
        self.btn.setEnabled(True)
        self._results = results

        if not results:
            self.status.setText("No results. Try fewer words or a different spelling.")
            self.idle_title.setText("Nothing found")
            self.idle_hint.setText("YouTube returned nothing for that search.")
            self.stack.setCurrentIndex(0)
            return

        self.status.setText(f"{len(results)} result{'s' if len(results) != 1 else ''}")
        self._render(results)
        self.stack.setCurrentIndex(1)

    def _on_error(self, message: str, sequence: int) -> None:
        if sequence != self._seq:
            return
        self.btn.setEnabled(True)
        self.status.setText(message)
        self.idle_title.setText("Search failed")
        self.idle_hint.setText(message)
        self.stack.setCurrentIndex(0)

    # -- results -----------------------------------------------------------
    def _render(self, results: list[dict]) -> None:
        _clear_layout(self.list_layout)
        for item in results:
            self.list_layout.addWidget(self._build_row(item))
        self.list_layout.addStretch(1)

    def _build_row(self, item: dict) -> Card:
        card = Card()
        card.setFixedHeight(78)
        card.setCursor(Qt.PointingHandCursor)
        card.setToolTip("Click the result to copy its link")

        layout = QHBoxLayout(card)
        layout.setContentsMargins(12, 11, 10, 11)
        layout.setSpacing(12)

        thumb = Thumbnail(94, 53, radius=8)
        thumb.set_url(item.get("thumbnail") or "")
        layout.addWidget(thumb, 0, Qt.AlignVCenter)

        column = QVBoxLayout()
        column.setSpacing(3)
        title = ElidedLabel(item.get("title") or "Untitled", Qt.ElideRight)
        title.setObjectName("H3")
        column.addWidget(title)

        bits = [
            item.get("uploader") or "",
            fmt_duration(item.get("duration")),
            fmt_views(item.get("views")),
        ]
        meta = ElidedLabel(" · ".join(bit for bit in bits if bit), Qt.ElideRight)
        meta.setObjectName("Dim")
        column.addWidget(meta)
        layout.addLayout(column, 1)

        copy = QPushButton("Copy link")
        copy.setObjectName("GhostSmall")
        copy.setIcon(icons.icon("copy", COLORS["text_dim"], 14))
        copy.setCursor(Qt.PointingHandCursor)
        copy.setToolTip(item.get("url") or "")
        copy.clicked.connect(lambda _checked=False, button=copy: self._copy(item, button))
        card.clicked.connect(lambda button=copy: self._copy(item, button))
        layout.addWidget(copy, 0, Qt.AlignVCenter)

        convert = icon_button("download", COLORS["accent"], 17, 34, "Convert to audio")
        convert.clicked.connect(lambda: self._convert(item))
        browser = icon_button("open", COLORS["text_dim"], 16, 34, "Open on YouTube")
        browser.clicked.connect(lambda: self._open(item))
        layout.addWidget(convert, 0, Qt.AlignVCenter)
        layout.addWidget(browser, 0, Qt.AlignVCenter)
        return card

    # -- actions -----------------------------------------------------------
    def _copy(self, item: dict, button: QPushButton | None = None) -> None:
        url = item.get("url") or ""
        if not url:
            return
        QApplication.clipboard().setText(url)
        self.win.show_toast("Link copied", "success")
        if button is None:
            return
        button.setText("Copied")
        button.setIcon(icons.icon("check", COLORS["success"], 14))
        QTimer.singleShot(1600, lambda: self._reset_copy(button))

    @staticmethod
    def _reset_copy(button: QPushButton) -> None:
        try:
            button.setText("Copy link")
            button.setIcon(icons.icon("copy", COLORS["text_dim"], 14))
        except RuntimeError:
            pass

    def _convert(self, item: dict) -> None:
        url = item.get("url") or ""
        if url:
            self.win.convert_page.add_urls([url])
            self.win.show_toast("Sent to Convert", "info")

    def _open(self, item: dict) -> None:
        url = item.get("url") or ""
        if url:
            QDesktopServices.openUrl(QUrl(url))


# --------------------------------------------------------------------------- #
# Library
# --------------------------------------------------------------------------- #
class LibraryPage(QWidget):
    def __init__(self, win) -> None:
        super().__init__()
        self.setObjectName("PlainPage")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.win = win
        self.cfg = win.config

        root = QVBoxLayout(self)
        root.setContentsMargins(36, 26, 36, 18)
        root.setSpacing(16)

        header = QHBoxLayout()
        header.setSpacing(12)
        column = QVBoxLayout()
        column.setSpacing(4)
        title = QLabel("Library")
        title.setObjectName("H1")
        subtitle = QLabel("Your converted tracks.")
        subtitle.setObjectName("Muted")
        column.addWidget(title)
        column.addWidget(subtitle)
        header.addLayout(column)
        header.addStretch(1)

        self.search = QLineEdit()
        self.search.setObjectName("Search")
        self.search.setPlaceholderText("Search library")
        self.search.setFixedWidth(260)
        self.search.setFixedHeight(40)
        self.search.addAction(icons.icon("search", COLORS["muted"], 16), QLineEdit.LeadingPosition)
        self.search.textChanged.connect(self._rebuild)
        header.addWidget(self.search, 0, Qt.AlignVCenter)

        self.clear_btn = ghost_button("Clear all")
        self.clear_btn.clicked.connect(self._clear_history)
        header.addWidget(self.clear_btn, 0, Qt.AlignVCenter)
        root.addLayout(header)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.host = QWidget()
        self.list_layout = QVBoxLayout(self.host)
        self.list_layout.setContentsMargins(0, 0, 8, 0)
        self.list_layout.setSpacing(8)
        self.scroll.setWidget(self.host)
        root.addWidget(self.scroll, 1)

        self.refresh()

    def refresh(self) -> None:
        self._rebuild()

    def _rebuild(self) -> None:
        query = self.search.text().strip().lower()
        history = self.cfg.history
        if query:
            history = [
                item
                for item in history
                if query in (item.get("title", "") + " " + item.get("uploader", "")).lower()
            ]

        _clear_layout(self.list_layout)
        self.clear_btn.setVisible(bool(self.cfg.history))

        if not history:
            message = "Nothing matches that search." if query else "Nothing here yet."
            empty = QLabel(message)
            empty.setObjectName("Dim")
            empty.setAlignment(Qt.AlignCenter)
            self.list_layout.addWidget(empty)
            self.list_layout.addStretch(1)
            return

        for item in history[:250]:
            self.list_layout.addWidget(self._build_row(item))
        self.list_layout.addStretch(1)

    def _build_row(self, item: dict) -> Card:
        card = Card()
        card.setFixedHeight(74)
        layout = QHBoxLayout(card)
        layout.setContentsMargins(12, 10, 10, 10)
        layout.setSpacing(12)

        thumb = Thumbnail(80, 46, radius=7)
        thumb.set_url(item.get("thumbnail") or "")
        layout.addWidget(thumb, 0, Qt.AlignVCenter)

        column = QVBoxLayout()
        column.setSpacing(3)
        title = ElidedLabel(item.get("title") or "Untitled", Qt.ElideRight)
        title.setObjectName("H3")
        column.addWidget(title)

        path = item.get("path") or ""
        exists = bool(path) and Path(path).is_file()
        suffix = Path(path).suffix.lstrip(".").upper() if path else ""
        bits = [item.get("uploader") or "", _format_date(item.get("ts")), suffix]
        meta = ElidedLabel(" · ".join(bit for bit in bits if bit), Qt.ElideRight)
        meta.setObjectName("Dim")
        column.addWidget(meta)
        layout.addLayout(column, 1)

        if not exists:
            missing = QLabel("Missing")
            missing.setObjectName("ChipError")
            layout.addWidget(missing, 0, Qt.AlignVCenter)

        open_btn = ghost_button("Open")
        open_btn.setEnabled(exists)
        open_btn.clicked.connect(lambda: self._open_file(path))
        reveal = icon_button("folder", COLORS["text_dim"], 15, 28, "Show in folder")
        reveal.clicked.connect(lambda: self._reveal(path))
        remove = icon_button("trash", COLORS["text_dim"], 15, 28, "Remove from library")
        remove.clicked.connect(lambda: self._remove(item))

        layout.addWidget(open_btn, 0, Qt.AlignVCenter)
        layout.addWidget(reveal, 0, Qt.AlignVCenter)
        layout.addWidget(remove, 0, Qt.AlignVCenter)
        return card

    def _open_file(self, path: str) -> None:
        if path and Path(path).is_file():
            self.win.open_path(path)

    def _reveal(self, path: str) -> None:
        if path:
            self.win.open_folder(str(Path(path).parent))

    def _remove(self, item: dict) -> None:
        self.cfg.remove_history(item.get("path") or "")
        self._rebuild()

    def _clear_history(self) -> None:
        if not self.cfg.history:
            return
        count = len(self.cfg.history)
        answer = QMessageBox.question(
            self,
            "Clear library",
            f"Remove all {count} entr{'ies' if count != 1 else 'y'}? The audio files stay on disk.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        self.cfg.clear_history()
        self._rebuild()
        self.win.show_toast("Library cleared", "info")


def _format_date(stamp) -> str:
    try:
        return datetime.fromtimestamp(int(stamp)).strftime("%b %d · %H:%M")
    except (TypeError, ValueError, OSError):
        return ""


# --------------------------------------------------------------------------- #
# Settings
# --------------------------------------------------------------------------- #
class SettingsPage(QWidget):
    changed = pyqtSignal()

    def __init__(self, win) -> None:
        super().__init__()
        self.setObjectName("PlainPage")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.win = win
        self.cfg = win.config
        self._release: updater.Release | None = None
        self._checker: updater.UpdateCheck | None = None
        self._downloader: updater.UpdateDownload | None = None
        self._checking = False
        self._manual_check = False

        root = QVBoxLayout(self)
        root.setContentsMargins(36, 26, 36, 18)
        root.setSpacing(16)

        header = QVBoxLayout()
        header.setSpacing(4)
        title = QLabel("Settings")
        title.setObjectName("H1")
        subtitle = QLabel("Output, metadata, and engine.")
        subtitle.setObjectName("Muted")
        header.addWidget(title)
        header.addWidget(subtitle)
        root.addLayout(header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        host = QWidget()
        self.body = QVBoxLayout(host)
        self.body.setContentsMargins(0, 0, 8, 0)
        self.body.setSpacing(12)
        scroll.setWidget(host)
        root.addWidget(scroll, 1)

        self._build_downloads()
        self._build_tags()
        self._build_behaviour()
        self._build_engine()
        self._build_updates()
        self._build_about()
        self.body.addStretch(1)

        footer = QHBoxLayout()
        footer.setSpacing(8)
        reset = ghost_button("Restore defaults")
        reset.clicked.connect(self._reset)
        data_folder = ghost_button("Open app data")
        data_folder.clicked.connect(self._open_data)
        version = QLabel(f"Sonora {APP_VERSION}")
        version.setObjectName("Dim")
        footer.addWidget(reset)
        footer.addWidget(data_folder)
        footer.addStretch(1)
        footer.addWidget(version)
        root.addLayout(footer)

        self.refresh_controls()

    # -- sections ----------------------------------------------------------
    def _section(self, title: str, subtitle: str) -> tuple[Card, QVBoxLayout]:
        card = Card()
        box = QVBoxLayout(card)
        box.setContentsMargins(20, 16, 20, 16)
        box.setSpacing(14)

        heading = QVBoxLayout()
        heading.setSpacing(2)
        label = QLabel(title)
        label.setObjectName("H2")
        note = QLabel(subtitle)
        note.setObjectName("Dim")
        note.setWordWrap(True)
        heading.addWidget(label)
        heading.addWidget(note)
        box.addLayout(heading)
        box.addWidget(divider())
        return card, box

    def _row(self, title: str, subtitle: str, control: QWidget) -> QWidget:
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)

        column = QVBoxLayout()
        column.setSpacing(2)
        label = QLabel(title)
        label.setObjectName("H3")
        column.addWidget(label)
        if subtitle:
            note = QLabel(subtitle)
            note.setObjectName("Dim")
            note.setWordWrap(True)
            column.addWidget(note)
        layout.addLayout(column, 1)
        layout.addWidget(control, 0, Qt.AlignVCenter)
        return row

    def _build_downloads(self) -> None:
        card, box = self._section("Downloads", "Where files go and how they're encoded.")

        folder_row = QWidget()
        folder_layout = QHBoxLayout(folder_row)
        folder_layout.setContentsMargins(0, 0, 0, 0)
        folder_layout.setSpacing(8)
        self.folder_label = ElidedLabel("", Qt.ElideMiddle)
        self.folder_label.setObjectName("Path")
        self.folder_label.setFixedWidth(280)
        choose = ghost_button("Change")
        choose.clicked.connect(self._choose_folder)
        folder_layout.addWidget(self.folder_label)
        folder_layout.addWidget(choose)
        box.addWidget(self._row("Save location", "Each track is written here.", folder_row))

        self.format_seg = SegmentedControl(
            [(fmt, fmt.upper()) for fmt in AUDIO_FORMATS], self.cfg.settings.audio_format
        )
        self.format_seg.changed.connect(self._on_format)
        box.addWidget(
            self._row("Audio format", "MP3 plays everywhere; FLAC and WAV are lossless.", self.format_seg)
        )

        self.quality_seg = SegmentedControl(QUALITY_PRESETS, self.cfg.settings.quality)
        self.quality_seg.changed.connect(self._on_quality)
        box.addWidget(self._row("Bitrate", "Higher is cleaner and larger · MP3 only.", self.quality_seg))

        self.style_seg = SegmentedControl(FILENAME_LABELS, self.cfg.settings.filename_style)
        self.style_seg.changed.connect(self._on_style)
        box.addWidget(self._row("File names", "How tracks are named on disk.", self.style_seg))

        self.concurrency = Stepper(self.cfg.settings.concurrency, 1, 4)
        self.concurrency.changed.connect(self._on_concurrency)
        box.addWidget(
            self._row("Simultaneous downloads", "More is faster but heavier on bandwidth.", self.concurrency)
        )
        self.body.addWidget(card)

    def _build_tags(self) -> None:
        card, box = self._section("Metadata", "Tags written into every file.")

        self.cover_toggle = ToggleSwitch(self.cfg.settings.embed_cover)
        self.cover_toggle.toggled.connect(lambda value: self._set("embed_cover", value))
        box.addWidget(self._row("Cover art", "Embed the video thumbnail as album art.", self.cover_toggle))

        self.meta_toggle = ToggleSwitch(self.cfg.settings.embed_metadata)
        self.meta_toggle.toggled.connect(lambda value: self._set("embed_metadata", value))
        box.addWidget(
            self._row("Title, artist and year", "Write ID3/MP4 tags into the file.", self.meta_toggle)
        )

        self.skip_toggle = ToggleSwitch(self.cfg.settings.skip_existing)
        self.skip_toggle.toggled.connect(lambda value: self._set("skip_existing", value))
        box.addWidget(
            self._row("Skip duplicates", "Leave files that already exist untouched.", self.skip_toggle)
        )
        self.body.addWidget(card)

    def _build_behaviour(self) -> None:
        card, box = self._section("Behaviour", "Notifications and what happens after a save.")

        self.notify_toggle = ToggleSwitch(self.cfg.settings.notify)
        self.notify_toggle.toggled.connect(lambda value: self._set("notify", value))
        box.addWidget(
            self._row("Desktop notifications", "Get a toast when a conversion finishes.", self.notify_toggle)
        )

        self.autoopen_toggle = ToggleSwitch(self.cfg.settings.auto_open)
        self.autoopen_toggle.toggled.connect(lambda value: self._set("auto_open", value))
        box.addWidget(
            self._row("Reveal after saving", "Open the folder when a track completes.", self.autoopen_toggle)
        )
        self.body.addWidget(card)

    def _build_engine(self) -> None:
        card, box = self._section("Engine", "FFmpeg handles encoding. Sonora finds it automatically.")
        self.ffmpeg_label = QLabel("")
        self.ffmpeg_label.setObjectName("Chip")
        locate = ghost_button("Locate ffmpeg.exe")
        locate.clicked.connect(self._locate_ffmpeg)

        holder = QWidget()
        holder_layout = QHBoxLayout(holder)
        holder_layout.setContentsMargins(0, 0, 0, 0)
        holder_layout.setSpacing(8)
        holder_layout.addWidget(self.ffmpeg_label)
        holder_layout.addWidget(locate)
        box.addWidget(self._row("FFmpeg", "Required for audio extraction.", holder))
        self.body.addWidget(card)

    def _build_updates(self) -> None:
        card, box = self._section("Updates", "Sonora checks GitHub releases for new versions.")

        self.update_status = QLabel("Updates haven't been checked yet.")
        self.update_status.setObjectName("Dim")
        self.update_status.setWordWrap(True)

        self.update_button = ghost_button("Check for updates")
        self.update_button.clicked.connect(self._on_update_clicked)

        holder = QWidget()
        holder_layout = QHBoxLayout(holder)
        holder_layout.setContentsMargins(0, 0, 0, 0)
        holder_layout.setSpacing(0)
        holder_layout.addWidget(self.update_button)

        box.addWidget(self._row("Installed version", f"Sonora {APP_VERSION}", holder))
        box.addWidget(self.update_status)

        self.autoupdate_toggle = ToggleSwitch(self.cfg.settings.check_updates)
        self.autoupdate_toggle.toggled.connect(lambda value: self._set("check_updates", value))
        box.addWidget(
            self._row("Check on startup", "Look for a new release when Sonora opens.", self.autoupdate_toggle)
        )
        self.body.addWidget(card)

    def _build_about(self) -> None:
        card, box = self._section("About", "Versions bundled with this build.")
        try:
            import yt_dlp

            engine = yt_dlp.version.__version__
        except Exception:
            engine = "unknown"
        label = QLabel(f"Sonora {APP_VERSION} · yt-dlp {engine} · Windows")
        label.setObjectName("Dim")
        box.addWidget(label)
        self.body.addWidget(card)

    # -- updates -----------------------------------------------------------
    def _on_update_clicked(self) -> None:
        if self._release is None:
            self.check_for_updates(manual=True)
        else:
            self._download_update()

    def check_for_updates(self, manual: bool = False) -> None:
        if self._checking:
            return
        self._checking = True
        self._manual_check = manual
        self.update_status.setText("Checking for updates...")
        self.update_button.setEnabled(False)
        if manual:
            self.update_button.setText("Checking...")

        checker = updater.UpdateCheck()
        checker.found.connect(self._on_update_found)
        checker.failed.connect(self._on_update_failed)
        self._checker = checker
        checker.start()

    def _on_update_found(self, release: updater.Release | None) -> None:
        self._checking = False
        self.update_button.setEnabled(True)

        if release is None:
            self.update_status.setText("You're on the latest version.")
            self._set_update_button("Check for updates", "Ghost")
            if self._manual_check:
                self.win.show_toast("Sonora is up to date", "success")
            return

        self._release = release
        size = f" ({fmt_size(release.size)})" if release.size else ""
        self.update_status.setText(f"Sonora {release.version} is available{size}.")
        self._set_update_button(f"Update to {release.version}", "PrimarySmall")
        self.win.convert_page.offer_update(release)
        self.win.show_toast(f"Sonora {release.version} is available", "info")

    def _on_update_failed(self, message: str) -> None:
        self._checking = False
        self.update_button.setEnabled(True)
        if self._release is None:
            self._set_update_button("Check for updates", "Ghost")
        if self._manual_check:
            self.update_status.setText(message)
            self.win.show_toast(message, "error")
        else:
            self.update_status.setText("Updates haven't been checked yet.")

    def start_update(self) -> None:
        """Used by the Convert page banner to jump straight into the download."""
        if self._release is None:
            self.check_for_updates(manual=True)
            return
        self._download_update()

    def _download_update(self) -> None:
        if self._release is None or self._downloader is not None:
            return
        self.update_button.setEnabled(False)
        self._set_update_button("Downloading...", "PrimarySmall")
        self.update_status.setText(f"Downloading Sonora {self._release.version}...")

        worker = updater.UpdateDownload(self._release)
        worker.progress.connect(self._on_download_progress)
        worker.finished.connect(self._on_download_ready)
        worker.failed.connect(self._on_download_failed)
        self._downloader = worker
        worker.start()

    def _on_download_progress(self, done: int, total: int) -> None:
        if self._release is None:
            return
        if total:
            percent = min(100, int(done * 100 / total))
            self.update_status.setText(f"Downloading Sonora {self._release.version}... {percent}%")
        else:
            self.update_status.setText(f"Downloading Sonora {self._release.version}... {fmt_size(done)}")

    def _on_download_ready(self, path: str) -> None:
        self._downloader = None
        self.update_status.setText("Starting the installer...")
        started, _pid = QProcess.startDetached(
            path, ["/SILENT", "/CLOSEAPPLICATIONS", "/NORESTART"]
        )
        if not started:
            self.update_status.setText("Couldn't start the installer. The download is in your Temp folder.")
            self.update_button.setEnabled(True)
            if self._release is not None:
                self._set_update_button(f"Update to {self._release.version}", "PrimarySmall")
            return
        QTimer.singleShot(400, QApplication.instance().quit)

    def _on_download_failed(self, message: str) -> None:
        self._downloader = None
        self.update_status.setText(message)
        self.update_button.setEnabled(True)
        if self._release is not None:
            self._set_update_button(f"Update to {self._release.version}", "PrimarySmall")
        self.win.show_toast(message, "error")

    def _set_update_button(self, text: str, object_name: str) -> None:
        self.update_button.setText(text)
        self.update_button.setObjectName(object_name)
        self.update_button.style().unpolish(self.update_button)
        self.update_button.style().polish(self.update_button)

    def _set(self, field: str, value) -> None:
        setattr(self.cfg.settings, field, value)
        self._apply()

    def _apply(self) -> None:
        self.cfg.settings.sanitized()
        self.cfg.save()
        self.changed.emit()

    def _on_format(self, value: str) -> None:
        self.cfg.settings.audio_format = value
        self.quality_seg.setEnabled(value == "mp3")
        self._apply()

    def _on_quality(self, value: str) -> None:
        self.cfg.settings.quality = value
        self._apply()

    def _on_style(self, value: str) -> None:
        self.cfg.settings.filename_style = value
        self._apply()

    def _on_concurrency(self, value: int) -> None:
        self.cfg.settings.concurrency = value
        self._apply()

    def _choose_folder(self) -> None:
        start = self.cfg.settings.output_dir or str(Path.home())
        folder = QFileDialog.getExistingDirectory(self, "Choose where to save audio", start)
        if not folder:
            return
        self.cfg.settings.output_dir = folder
        self._apply()
        self.refresh_controls()

    def _locate_ffmpeg(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select ffmpeg.exe", str(Path.home()), "FFmpeg (ffmpeg.exe);;All files (*.*)"
        )
        if not path:
            return
        self.cfg.settings.ffmpeg_path = path
        self._apply()
        self.refresh_controls()
        self.win.refresh_engine_status()

    def _open_data(self) -> None:
        self.win.open_folder(str(self.cfg.path.parent))

    def _reset(self) -> None:
        self.cfg.reset_settings()
        self.refresh_controls()
        self.changed.emit()
        self.win.show_toast("Settings restored to defaults", "info")

    def refresh_controls(self) -> None:
        settings = self.cfg.settings
        self.format_seg.set_value(settings.audio_format)
        self.quality_seg.set_value(settings.quality)
        self.quality_seg.setEnabled(settings.audio_format == "mp3")
        self.style_seg.set_value(settings.filename_style)
        self.concurrency.set_value(settings.concurrency)
        self.folder_label.setText(short_path(settings.output_dir, 48))
        self.folder_label.setToolTip(settings.output_dir)

        for widget, value in (
            (self.cover_toggle, settings.embed_cover),
            (self.meta_toggle, settings.embed_metadata),
            (self.skip_toggle, settings.skip_existing),
            (self.notify_toggle, settings.notify),
            (self.autoupdate_toggle, settings.check_updates),
            (self.autoopen_toggle, settings.auto_open),
        ):
            widget.blockSignals(True)
            widget.setChecked(value)
            widget.blockSignals(False)

        directory = find_ffmpeg(settings.ffmpeg_path)
        if directory:
            self.ffmpeg_label.setText("Found")
            self.ffmpeg_label.setObjectName("ChipDone")
            self.ffmpeg_label.setToolTip(directory)
        else:
            self.ffmpeg_label.setText("Not found")
            self.ffmpeg_label.setObjectName("ChipError")
            self.ffmpeg_label.setToolTip("")
        self.ffmpeg_label.style().unpolish(self.ffmpeg_label)
        self.ffmpeg_label.style().polish(self.ffmpeg_label)
