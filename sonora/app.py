"""Application bootstrap."""

from __future__ import annotations

import ctypes
import sys
import traceback

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont
from PyQt5.QtWidgets import QApplication, QMessageBox

from .core.config import Config
from .core.paths import APP_NAME, APP_TAGLINE, APP_VERSION, find_ffmpeg, log_dir
from .ui import icons, theme
from .ui.main_window import MainWindow


def _prepare_windows() -> None:
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Sonora.AudioConverter")
    except Exception:
        pass


def _install_excepthook() -> None:
    def hook(exc_type, exc_value, exc_tb) -> None:
        text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        try:
            (log_dir() / "crash.log").write_text(text, encoding="utf-8")
        except Exception:
            pass
        if QApplication.instance() is not None:
            try:
                QMessageBox.critical(
                    None,
                    "Sonora hit a problem",
                    f"{exc_value}\n\nDetails were written to:\n{log_dir() / 'crash.log'}",
                )
            except Exception:
                pass
        sys.__excepthook__(exc_type, exc_value, exc_tb)

    sys.excepthook = hook


SELFTEST_URL = "https://www.youtube.com/watch?v=jNQXAC9IVRw"


def run_self_test() -> int:
    """Headless check used to verify a packaged build. Writes logs/selftest.log."""
    lines: list[str] = []
    ok = True
    try:
        import yt_dlp

        lines.append(f"yt-dlp {yt_dlp.version.__version__}")
        options = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "socket_timeout": 25,
            "cachedir": False,
        }
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(SELFTEST_URL, download=False)
        lines.append(f"probe ok: {info.get('title')} ({info.get('id')})")
    except Exception as exc:  # noqa: BLE001 - reported in the log
        ok = False
        lines.append(f"probe failed: {exc}")

    try:
        import yt_dlp

        search_options = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "extract_flat": "in_playlist",
            "noplaylist": True,
            "socket_timeout": 25,
            "cachedir": False,
        }
        with yt_dlp.YoutubeDL(search_options) as ydl:
            found = ydl.extract_info("ytsearch3:lofi hip hop", download=False)
        entries = (found or {}).get("entries") or []
        lines.append(f"search ok: {len(entries)} results")
        if not entries:
            ok = False
    except Exception as exc:  # noqa: BLE001 - reported in the log
        ok = False
        lines.append(f"search failed: {exc}")

    ffmpeg = find_ffmpeg()
    lines.append(f"ffmpeg: {ffmpeg or 'MISSING'}")
    if not ffmpeg:
        ok = False

    try:
        import mutagen

        lines.append(f"mutagen {mutagen.version_string}")
    except Exception as exc:  # noqa: BLE001 - reported in the log
        ok = False
        lines.append(f"mutagen failed: {exc}")

    text = "\n".join(lines)
    try:
        (log_dir() / "selftest.log").write_text(text, encoding="utf-8")
    except Exception:
        pass
    return 0 if ok else 1


def main() -> int:
    if "--self-test" in sys.argv[1:]:
        return run_self_test()

    _prepare_windows()
    _install_excepthook()

    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    try:
        QApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
        )
    except Exception:
        pass

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setWindowIcon(icons.app_icon())
    app.setStyle("Fusion")
    app.setFont(QFont(theme.font_family(), 9))
    app.setStyleSheet(theme.stylesheet())

    config = Config()
    window = MainWindow(config)
    window.setWindowTitle(f"{APP_NAME} — {APP_TAGLINE}")
    window.show()
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
