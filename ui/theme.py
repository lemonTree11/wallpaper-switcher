# -*- coding: utf-8 -*-
"""界面主题：电影感深色调 + QSS 样式表。

配色思路是"青橙调"（teal & orange）——阴影压成偏蓝的近黑，高光用暖琥珀色，
两者对比就是电影调色最常见的骨架。交互色只留一个琥珀，青色只做点缀（运行状态点），
避免颜色打架。

Qt 默认外观是"系统设置对话框"风格，重做视觉主要靠两件事：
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

# 电影感配色：近黑偏蓝的底 + 暖琥珀高光 + 极少量青色点缀
BG_TOP = "#0d141c"
BG_BOTTOM = "#070a0e"
CARD = "#101720"
CARD_HI = "#131b25"
FIELD = "#161f29"
BORDER = "#1f2b36"
BORDER_HI = "#2c3d4a"
TEXT = "#e8edf3"
MUTED = "#8593a4"
ACCENT = "#e3a75e"
ACCENT_HOVER = "#efba76"
ACCENT_DOWN = "#c98f47"
DARK_TEXT = "#191106"
TEAL = "#4fb3c0"

QSS = f"""
QWidget {{
    background: transparent;
    color: {TEXT};
    font-size: 12px;
}}

QFrame#Window {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                stop:0 {BG_TOP}, stop:1 {BG_BOTTOM});
    border: 1px solid {BORDER};
}}

QFrame#TitleBar {{
    background: transparent;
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
    background-color: #1d2832;
}}

QToolButton#CloseBtn:hover {{
    background-color: #b8443f;
}}

QFrame#Card {{
    background-color: {CARD};
    border: 1px solid {BORDER};
    border-radius: 10px;
}}

QLabel#CardTitle {{
    font-size: 11px;
    color: {MUTED};
}}

QLabel#Caption {{
    font-size: 11px;
    color: {MUTED};
}}

QLabel#FieldLabel {{
    font-size: 11px;
    color: {MUTED};
}}

QLabel#CurrentName {{
    font-size: 12px;
    color: {TEXT};
}}

QLabel#FolderName {{
    font-size: 12px;
    color: {MUTED};
}}

QLabel#Countdown {{
    font-size: 22px;
    font-weight: 600;
    color: {ACCENT};
}}

QLabel#Badge {{
    font-size: 11px;
    color: {MUTED};
    background-color: {FIELD};
    border: 1px solid {BORDER};
    border-radius: 9px;
    padding: 1px 8px;
}}

QLabel#Dot {{
    color: {TEAL};
    font-size: 12px;
}}

QLineEdit {{
    background-color: {FIELD};
    border: 1px solid {BORDER};
    border-radius: 7px;
    padding: 7px 9px;
    selection-background-color: {ACCENT};
    selection-color: {DARK_TEXT};
}}

QLineEdit:focus {{
    border: 1px solid {ACCENT};
}}

QSpinBox, QComboBox {{
    background-color: {FIELD};
    border: 1px solid {BORDER};
    border-radius: 7px;
    padding: 6px 9px;
    min-height: 18px;
}}

QSpinBox {{
    padding-right: 24px;
}}

QComboBox {{
    padding-right: 28px;
}}

QSpinBox:focus, QComboBox:focus {{
    border: 1px solid {ACCENT};
}}

QComboBox::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: center right;
    border: none;
    background: transparent;
    width: 24px;
}}

QComboBox::down-arrow {{
    image: url("{ASSET_URL}/chevron_down.png");
    width: 11px;
    height: 11px;
}}

QComboBox QAbstractItemView {{
    background-color: {CARD_HI};
    border: 1px solid {BORDER_HI};
    border-radius: 8px;
    selection-background-color: {ACCENT};
    selection-color: {DARK_TEXT};
    outline: none;
    padding: 4px;
}}

QComboBox QAbstractItemView::item {{
    min-height: 26px;
    padding-left: 6px;
    border-radius: 5px;
}}

QSpinBox::up-button, QSpinBox::down-button {{
    subcontrol-origin: border;
    width: 18px;
    background: transparent;
    border: none;
}}

QSpinBox::up-button {{
    subcontrol-position: top right;
    margin: 3px 3px 0px 0px;
}}

QSpinBox::down-button {{
    subcontrol-position: bottom right;
    margin: 0px 3px 3px 0px;
}}

QSpinBox::up-arrow {{
    image: url("{ASSET_URL}/spin_up.png");
    width: 7px;
    height: 7px;
}}

QSpinBox::down-arrow {{
    image: url("{ASSET_URL}/spin_down.png");
    width: 7px;
    height: 7px;
}}

QPushButton {{
    background-color: {FIELD};
    border: 1px solid {BORDER};
    border-radius: 7px;
    padding: 8px 14px;
    color: {TEXT};
}}

QPushButton:hover {{
    background-color: #1d2832;
    border: 1px solid {BORDER_HI};
}}

QPushButton:pressed {{
    background-color: #131b23;
}}

QPushButton#Primary {{
    background-color: {ACCENT};
    border: none;
    color: {DARK_TEXT};
    font-weight: 600;
    padding: 9px 14px;
}}

QPushButton#Primary:hover {{
    background-color: {ACCENT_HOVER};
}}

QPushButton#Primary:pressed {{
    background-color: {ACCENT_DOWN};
}}

QPushButton#Ghost {{
    background: transparent;
    border: 1px solid {BORDER};
    color: {MUTED};
    padding: 6px 10px;
}}

QPushButton#Ghost:hover {{
    color: {TEXT};
    border: 1px solid {BORDER_HI};
    background-color: #16202a;
}}

QPushButton#Link {{
    background: transparent;
    border: none;
    color: {MUTED};
    font-size: 11px;
    padding: 4px 2px;
}}

QPushButton#Link:hover {{
    color: {TEXT};
}}

QPushButton#Link:checked {{
    color: {ACCENT};
}}

QCheckBox {{
    spacing: 7px;
    color: {MUTED};
    font-size: 11px;
}}

QCheckBox::indicator {{
    width: 14px;
    height: 14px;
    border-radius: 4px;
    border: 1px solid #34434f;
    background-color: {FIELD};
}}

QCheckBox::indicator:hover {{
    border: 1px solid {BORDER_HI};
}}

QCheckBox::indicator:checked {{
    background-color: {ACCENT};
    border: 1px solid {ACCENT};
    image: url("{ASSET_URL}/check.png");
}}

QCheckBox:checked {{
    color: {TEXT};
}}

QPlainTextEdit {{
    background-color: #0a1016;
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 6px 8px;
    color: #9fadbd;
    font-family: Consolas, "Microsoft YaHei UI", monospace;
    font-size: 11px;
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
    width: 8px;
    margin: 2px;
}}

QScrollBar::handle:vertical {{
    background: #26333f;
    border-radius: 4px;
    min-height: 22px;
}}

QScrollBar::handle:vertical:hover {{
    background: #354552;
}}

QScrollBar:horizontal {{
    background: transparent;
    height: 8px;
    margin: 2px;
}}

QScrollBar::handle:horizontal {{
    background: #26333f;
    border-radius: 4px;
    min-width: 22px;
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
}}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0;
}}

QSizeGrip {{
    background: transparent;
    width: 12px;
    height: 12px;
}}

QToolTip {{
    background-color: {CARD_HI};
    color: {TEXT};
    border: 1px solid {BORDER_HI};
    padding: 5px 8px;
}}

QMenu {{
    background-color: {CARD};
    border: 1px solid {BORDER_HI};
    border-radius: 8px;
    padding: 5px;
}}

QMenu::item {{
    padding: 7px 22px 7px 12px;
    border-radius: 5px;
    color: {TEXT};
}}

QMenu::item:selected {{
    background-color: {ACCENT};
    color: {DARK_TEXT};
}}

QMenu::separator {{
    height: 1px;
    background: {BORDER};
    margin: 4px 6px;
}}

QDialog, QMessageBox {{
    background-color: {CARD};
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
    """原生标题栏染色（Windows 10 18985+ / Windows 11 才生效）。

    本程序主窗口现在是无边框自绘标题栏，这个函数只是给可能出现的原生小窗
    （比如自建的对话框）兜底；老系统上调用会失败，静默忽略即可。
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
