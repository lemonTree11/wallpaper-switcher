# -*- coding: utf-8 -*-
"""界面主题：深色配色 + QSS 样式表。

Qt 默认外观是「系统设置对话框」风格，重做视觉主要靠两件事：
1. 切到 Fusion 风格，保证各控件绘制基准一致，QSS 才吃得进去；
2. 用 QSS 定义颜色、圆角、间距、悬停态；自定义控件靠 objectName 区分。
"""

from __future__ import annotations

import ctypes
import sys
from pathlib import Path

from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
ICON_ICO = ASSETS / "app.ico"
ICON_PNG = ASSETS / "app.png"
ICON_TRAY = ASSETS / "tray.png"
ASSET_URL = ASSETS.as_posix()   # QSS 里 url() 用正斜杠最稳

# 配色：深炭灰底 + 暖金强调色，和图标一致
BG = "#12141a"
CARD = "#1a1d24"
FIELD = "#20242d"
BORDER = "#2a2f3a"
TEXT = "#e8ebf0"
MUTED = "#98a1b0"
ACCENT = "#d6a648"
ACCENT_HOVER = "#e4b95e"
ACCENT_DOWN = "#c1953c"
DARK_TEXT = "#1a1205"
OK = "#57c08a"

QSS = f"""
QWidget {{
    background-color: {BG};
    color: {TEXT};
    font-size: 13px;
}}

QLabel {{
    background: transparent;
}}

QLabel#Title {{
    font-size: 18px;
    font-weight: 600;
    color: {TEXT};
}}

QLabel#Subtitle {{
    font-size: 12px;
    color: {MUTED};
}}

QLabel#CardTitle {{
    font-size: 12px;
    color: {MUTED};
    padding-left: 2px;
}}

QLabel#Countdown {{
    font-size: 26px;
    font-weight: 600;
    color: {ACCENT};
}}

QLabel#CountValue {{
    font-size: 13px;
    color: {TEXT};
}}

QLabel#CurrentName {{
    font-size: 13px;
    color: {MUTED};
}}

QFrame#Card {{
    background-color: {CARD};
    border: 1px solid {BORDER};
    border-radius: 12px;
}}

QFrame#Window {{
    background-color: {BG};
    border: 1px solid {BORDER};
}}

QFrame#TitleBar {{
    background-color: #15171e;
    border: none;
    border-bottom: 1px solid {BORDER};
}}

QLabel#TitleBarText {{
    color: {MUTED};
    font-size: 12px;
}}

QToolButton#WinBtn, QToolButton#CloseBtn {{
    background: transparent;
    border: none;
    border-radius: 6px;
    padding: 0px;
}}

QToolButton#WinBtn:hover {{
    background-color: #262b35;
}}

QToolButton#CloseBtn:hover {{
    background-color: #d64545;
}}

QSizeGrip {{
    background: transparent;
    width: 12px;
    height: 12px;
}}

QLineEdit {{
    background-color: {FIELD};
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 8px 10px;
    selection-background-color: {ACCENT};
    selection-color: {DARK_TEXT};
}}

QLineEdit:focus {{
    border: 1px solid {ACCENT};
}}

QSpinBox, QComboBox {{
    background-color: {FIELD};
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 7px 10px;
    min-height: 18px;
}}

QSpinBox {{
    padding-right: 26px;
}}

QComboBox {{
    padding-right: 30px;
}}

QSpinBox:focus, QComboBox:focus {{
    border: 1px solid {ACCENT};
}}

QComboBox::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: center right;
    border: none;
    background: transparent;
    width: 26px;
}}

QComboBox::down-arrow {{
    image: url("{ASSET_URL}/chevron_down.png");
    width: 12px;
    height: 12px;
}}

QSpinBox::up-button, QSpinBox::down-button {{
    subcontrol-origin: border;
    width: 20px;
    background: transparent;
    border: none;
}}

QSpinBox::up-button {{
    subcontrol-position: top right;
    margin: 4px 4px 0px 0px;
}}

QSpinBox::down-button {{
    subcontrol-position: bottom right;
    margin: 0px 4px 4px 0px;
}}

QSpinBox::up-arrow {{
    image: url("{ASSET_URL}/spin_up.png");
    width: 8px;
    height: 8px;
}}

QSpinBox::down-arrow {{
    image: url("{ASSET_URL}/spin_down.png");
    width: 8px;
    height: 8px;
}}

QSpinBox::up-arrow:hover, QSpinBox::down-arrow:hover {{
    width: 9px;
    height: 9px;
}}

QComboBox QAbstractItemView {{
    background-color: {FIELD};
    border: 1px solid {BORDER};
    selection-background-color: {ACCENT};
    selection-color: {DARK_TEXT};
    outline: none;
    padding: 4px;
}}

QComboBox QAbstractItemView::item {{
    min-height: 28px;
    padding-left: 6px;
    border-radius: 6px;
}}

QPushButton {{
    background-color: {FIELD};
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 9px 16px;
    color: {TEXT};
}}

QPushButton:hover {{
    background-color: #262b35;
    border: 1px solid #333a46;
}}

QPushButton:pressed {{
    background-color: #1b1f27;
}}

QPushButton#Primary {{
    background-color: {ACCENT};
    border: none;
    color: {DARK_TEXT};
    font-weight: 600;
}}

QPushButton#Primary:hover {{
    background-color: {ACCENT_HOVER};
}}

QPushButton#Primary:pressed {{
    background-color: {ACCENT_DOWN};
}}

QCheckBox {{
    spacing: 8px;
    color: {MUTED};
}}

QCheckBox::indicator {{
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid #3a4150;
    background-color: {FIELD};
}}

QCheckBox::indicator:checked {{
    background-color: {ACCENT};
    border: 1px solid {ACCENT};
}}

QPlainTextEdit {{
    background-color: #0e1015;
    border: 1px solid {BORDER};
    border-radius: 10px;
    padding: 8px;
    color: #b9c2d0;
    font-family: Consolas, "Microsoft YaHei UI", monospace;
    font-size: 12px;
}}

QScrollArea {{
    background: transparent;
    border: none;
}}

QScrollArea > QWidget > QWidget {{
    background: transparent;
}}

QScrollBar:vertical {{
    background: transparent;
    width: 10px;
    margin: 4px 2px 4px 2px;
}}

QScrollBar::handle:vertical {{
    background: #333a46;
    border-radius: 5px;
    min-height: 24px;
}}

QScrollBar::handle:vertical:hover {{
    background: #414a59;
}}

QScrollBar:horizontal {{
    background: transparent;
    height: 10px;
    margin: 2px 4px 2px 4px;
}}

QScrollBar::handle:horizontal {{
    background: #333a46;
    border-radius: 5px;
    min-width: 24px;
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
}}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0;
}}

QToolTip {{
    background-color: {FIELD};
    color: {TEXT};
    border: 1px solid {BORDER};
    padding: 6px 8px;
}}

QMenu {{
    background-color: {CARD};
    border: 1px solid {BORDER};
    border-radius: 10px;
    padding: 6px;
}}

QMenu::item {{
    padding: 8px 24px 8px 14px;
    border-radius: 6px;
    color: {TEXT};
}}

QMenu::item:selected {{
    background-color: {ACCENT};
    color: {DARK_TEXT};
}}

QMenu::separator {{
    height: 1px;
    background: {BORDER};
    margin: 5px 8px;
}}
"""


def app_icon() -> QIcon:
    """优先用 ico（含多尺寸），拿不到就退回 png。"""
    for path in (ICON_ICO, ICON_PNG):
        if path.exists():
            return QIcon(str(path))
    return QIcon()


def tray_icon() -> QIcon:
    """托盘图标：透明底粗笔画版本，比应用图标在 16px 下更清楚。"""
    if ICON_TRAY.exists():
        return QIcon(str(ICON_TRAY))
    return app_icon()


def asset_icon(name: str) -> QIcon:
    """取 assets 下的小图标（窗口按钮、下拉箭头等）。"""
    path = ASSETS / name
    return QIcon(str(path)) if path.exists() else QIcon()


def apply_theme(app: QApplication) -> None:
    # Fusion 是跨平台绘制引擎，样式表在它上面表现最稳定，不会被系统主题吃掉
    app.setStyle("Fusion")
    app.setFont(QFont("Microsoft YaHei UI", 10))
    app.setStyleSheet(QSS)
    icon = app_icon()
    if not icon.isNull():
        app.setWindowIcon(icon)


def apply_dark_title_bar(widget) -> None:
    """让 Windows 自带的标题栏也变深色，否则深色内容顶着一条亮白标题栏很割裂。

    走 DwmSetWindowAttribute：20 是 Windows 10 20H1 之后的属性，19 是更早的预览期编号，
    两个都试一遍，都失败就静默放弃（不影响功能，只是标题栏保持系统配色）。
    """
    if sys.platform != "win32":
        return
    try:
        hwnd = int(widget.winId())
        if not hwnd:
            return
        enabled = ctypes.c_int(1)
        for attr in (20, 19):
            result = ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, attr, ctypes.byref(enabled), ctypes.sizeof(enabled)
            )
            if result == 0:
                return
    except Exception:
        pass
