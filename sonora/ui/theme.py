"""Colour tokens and the global stylesheet."""

from __future__ import annotations

from string import Template

from PyQt5.QtGui import QFontDatabase

COLORS = {
    "bg": "#070707",
    "panel": "#0A0A0A",
    "card": "#101010",
    "card_hover": "#151515",
    "card_soft": "#0C0C0C",
    "border": "#242424",
    "border_soft": "#171717",
    "text": "#F2F2F2",
    "text_dim": "#A3A3A3",
    "muted": "#6A6A6A",
    "accent": "#D4D4D4",
    "accent2": "#8F8F8F",
    "accent_soft": "rgba(255, 255, 255, 0.07)",
    "accent_ink": "#0A0A0A",
    "success": "#F2F2F2",
    "danger": "#C9C9C9",
    "warn": "#D4D4D4",
    "scroll": "#2C2C2C",
}

_QSS = Template(
    """
QWidget {
    color: $text;
    font-family: "$font";
    font-size: 13px;
}
QWidget#ConvertPage,
QWidget#PlainPage {
    background: transparent;
}
QFrame#TitleBar {
    background: $panel;
    border-bottom: 1px solid $border_soft;
}
QFrame#Sidebar {
    background: $panel;
    border-right: 1px solid $border_soft;
}
QFrame#Card,
QFrame#CardSoft {
    background: transparent;
    border: none;
    border-radius: 12px;
}
QFrame#WarnCard {
    background: rgba(255, 255, 255, 0.04);
    border: 1px solid $border;
    border-radius: 10px;
}
QFrame#UpdateCard {
    background: rgba(255, 255, 255, 0.06);
    border: 1px solid #343434;
    border-radius: 10px;
}
QFrame#Toast {
    background: #161616;
    border: 1px solid #2B2B2B;
    border-radius: 8px;
}
QFrame#Divider {
    background: $border_soft;
    max-height: 1px;
    border: none;
}
QLabel {
    background: transparent;
}
QLabel#H1 {
    font-size: 26px;
    font-weight: 700;
}
QLabel#H2 {
    font-size: 15px;
    font-weight: 600;
}
QLabel#H3 {
    font-size: 13px;
    font-weight: 600;
}
QLabel#Muted {
    color: $text_dim;
}
QLabel#Dim {
    color: $muted;
    font-size: 12px;
}
QLabel#ToastText {
    font-size: 12px;
    font-weight: 500;
}
QLabel#Chip {
    background: #171717;
    color: $text_dim;
    border-radius: 6px;
    padding: 2px 8px;
    font-size: 11px;
    font-weight: 600;
}
QLabel#ChipAccent {
    background: #1D1D1D;
    color: $text;
    border-radius: 6px;
    padding: 3px 9px;
    font-size: 11px;
    font-weight: 700;
}
QLabel#ChipDone {
    background: #1A1A1A;
    color: $text;
    border-radius: 6px;
    padding: 2px 8px;
    font-size: 11px;
    font-weight: 700;
}
QLabel#ChipError {
    background: transparent;
    color: $text_dim;
    border: 1px solid #303030;
    border-radius: 6px;
    padding: 2px 8px;
    font-size: 11px;
    font-weight: 600;
}
QLabel#Path {
    color: $text_dim;
    font-size: 12px;
}
QLabel#Value {
    color: $text_dim;
    font-size: 12px;
    font-weight: 600;
}
QLineEdit#UrlInput,
QLineEdit#SearchInput,
QLineEdit#Search {
    background: #0D0D0D;
    border: 1px solid $border;
    border-radius: 10px;
    color: $text;
    selection-background-color: $text;
    selection-color: $accent_ink;
}
QLineEdit#UrlInput,
QLineEdit#SearchInput {
    padding: 0 14px 0 42px;
    font-size: 14px;
}
QLineEdit#Search {
    padding: 0 12px 0 36px;
    font-size: 13px;
}
QLineEdit#UrlInput:focus,
QLineEdit#SearchInput:focus,
QLineEdit#Search:focus {
    border: 1px solid #454545;
    background: #111111;
}
QLineEdit {
    background: #0D0D0D;
    border: 1px solid $border;
    border-radius: 10px;
    padding: 8px 12px;
    color: $text;
}
QPushButton#Primary {
    background: $text;
    color: $accent_ink;
    border: none;
    border-radius: 10px;
    font-size: 13px;
    font-weight: 600;
    padding: 0 22px;
}
QPushButton#Primary:hover {
    background: #FFFFFF;
}
QPushButton#Primary:pressed {
    background: #CFCFCF;
}
QPushButton#Primary:disabled {
    background: #1A1A1A;
    color: #5A5A5A;
}
QPushButton#PrimarySmall {
    background: $text;
    color: $accent_ink;
    border: none;
    border-radius: 8px;
    font-size: 12px;
    font-weight: 600;
    padding: 5px 12px;
}
QPushButton#PrimarySmall:hover {
    background: #FFFFFF;
}
QPushButton#PrimarySmall:pressed {
    background: #CFCFCF;
}
QPushButton#PrimarySmall:disabled {
    background: #1A1A1A;
    color: #5A5A5A;
}
QPushButton#Ghost {
    background: transparent;
    border: 1px solid #2C2C2C;
    border-radius: 8px;
    color: $text_dim;
    padding: 6px 13px;
    font-weight: 600;
    font-size: 12px;
}
QPushButton#Ghost:hover {
    background: #151515;
    color: $text;
    border-color: #3A3A3A;
}
QPushButton#Ghost:pressed {
    background: #1C1C1C;
}
QPushButton#Ghost:disabled {
    color: #4D4D4D;
    border-color: $border_soft;
}
QPushButton#GhostSmall {
    background: transparent;
    border: 1px solid #2C2C2C;
    border-radius: 7px;
    color: $text_dim;
    padding: 4px 10px;
    font-weight: 600;
    font-size: 12px;
}
QPushButton#GhostSmall:hover {
    background: #1C1C1C;
    border-color: #3A3A3A;
    color: $text;
}
QPushButton#ChipBtn {
    background: #161616;
    color: $text_dim;
    border: 1px solid #262626;
    border-radius: 7px;
    padding: 4px 10px;
    font-size: 11px;
    font-weight: 600;
}
QPushButton#ChipBtn:hover {
    background: #1F1F1F;
    color: $text;
    border-color: #333333;
}
QPushButton#Icon {
    background: transparent;
    border: none;
    border-radius: 7px;
}
QPushButton#Icon:hover {
    background: #1C1C1C;
}
QPushButton#Icon:pressed {
    background: #242424;
}
QPushButton#Win {
    background: transparent;
    border: none;
    border-radius: 6px;
}
QPushButton#Win:hover {
    background: #1F1F1F;
}
QPushButton#WinClose {
    background: transparent;
    border: none;
    border-radius: 6px;
}
QPushButton#WinClose:hover {
    background: #2A2A2A;
}
QPushButton#Nav {
    text-align: left;
    padding: 0 12px;
    border: none;
    border-radius: 8px;
    background: transparent;
    color: $text_dim;
    font-weight: 600;
    font-size: 13px;
}
QPushButton#Nav:hover {
    background: #121212;
    color: $text;
}
QPushButton#Nav:checked {
    background: #1A1A1A;
    color: $text;
}
QPushButton#SegItem {
    background: transparent;
    border: none;
    border-radius: 7px;
    padding: 5px 12px;
    color: $text_dim;
    font-weight: 600;
    font-size: 12px;
}
QPushButton#SegItem:hover {
    color: $text;
}
QPushButton#SegItem:checked {
    background: #262626;
    color: $text;
}
QWidget#Segmented {
    background: #0D0D0D;
    border: 1px solid $border_soft;
    border-radius: 9px;
}
QScrollArea {
    background: transparent;
    border: none;
}
QScrollArea > QWidget > QWidget {
    background: transparent;
}
QScrollBar:vertical {
    background: transparent;
    width: 10px;
    margin: 4px 2px;
}
QScrollBar::handle:vertical {
    background: #2C2C2C;
    border-radius: 3px;
    min-height: 32px;
}
QScrollBar::handle:vertical:hover {
    background: #3A3A3A;
}
QScrollBar::add-line:vertical,
QScrollBar::sub-line:vertical {
    height: 0;
    width: 0;
}
QScrollBar::add-page:vertical,
QScrollBar::sub-page:vertical {
    background: transparent;
}
QScrollBar:horizontal {
    height: 0;
}
QSizeGrip {
    background: transparent;
}
QMenu {
    background: #141414;
    border: 1px solid #2A2A2A;
    border-radius: 8px;
    padding: 5px;
}
QMenu::item {
    padding: 6px 18px;
    border-radius: 6px;
    color: $text_dim;
}
QMenu::item:selected {
    background: #202020;
    color: $text;
}
QToolTip {
    background: #1C1C1C;
    color: $text;
    border: 1px solid #333333;
    border-radius: 6px;
    padding: 5px 8px;
}
"""
)


def font_family() -> str:
    try:
        families = set(QFontDatabase().families())
    except Exception:
        return "Segoe UI"
    for candidate in ("Segoe UI Variable Text", "Segoe UI", "Inter", "SF Pro Text", "Arial"):
        if candidate in families:
            return candidate
    return "Segoe UI"


def stylesheet() -> str:
    values = dict(COLORS)
    values["font"] = font_family()
    return _QSS.substitute(values)
