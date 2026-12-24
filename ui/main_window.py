# -*- coding: utf-8 -*-
"""M2 主窗口：选文件夹、设间隔、开始/暂停、手动切下一张、托盘常驻。"""

from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizeGrip,
    QSizePolicy,
    QSpinBox,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from core import scanner
from core.config import Config
from core.scheduler import RotationScheduler
from core.setter import STYLE_LABELS, STYLES, apply_style, set_desktop
from ui.theme import app_icon, apply_dark_title_bar, asset_icon

# 文件夹内容可能在别处被增删，每隔一段时间重新扫一遍
RESCAN_INTERVAL = 300


class TitleBar(QFrame):
    """自绘标题栏：按住拖动窗口，右侧是最小化与关闭。

    为什么要自己画：Windows 10 1809 这类版本没有暗色标题栏的 DWM 支持，
    系统标题栏只能保持亮色，压在深色内容上很割裂。整窗去掉边框、标题栏自绘，
    外观才统一。
    """

    def __init__(self, window: "MainWindow") -> None:
        super().__init__(window)
        self.setObjectName("TitleBar")
        self.setFixedHeight(38)
        self._window = window
        self._drag_offset = None

        row = QHBoxLayout(self)
        row.setContentsMargins(12, 0, 8, 0)
        row.setSpacing(8)

        icon = app_icon()
        if not icon.isNull():
            logo = QLabel(self)
            logo.setPixmap(icon.pixmap(18, 18))
            logo.setFixedSize(18, 18)
            row.addWidget(logo)

        text = QLabel(window.windowTitle(), self)
        text.setObjectName("TitleBarText")
        row.addWidget(text)
        row.addStretch(1)

        self.btn_min = self._button("WinBtn", "win_min.png", "最小化")
        self.btn_min.clicked.connect(window.showMinimized)
        self.btn_close = self._button("CloseBtn", "win_close.png", "关闭（最小化到托盘）")
        self.btn_close.clicked.connect(window.close)
        row.addWidget(self.btn_min)
        row.addWidget(self.btn_close)

    def _button(self, object_name: str, icon_name: str, tip: str) -> QToolButton:
        btn = QToolButton(self)
        btn.setObjectName(object_name)
        btn.setFixedSize(30, 26)
        btn.setIcon(asset_icon(icon_name))
        btn.setIconSize(QSize(12, 12))
        btn.setToolTip(tip)
        btn.setCursor(Qt.PointingHandCursor)
        return btn

    # 拖动：记住按下时鼠标与窗口左上角的差值，移动时按差值平移窗口
    def mousePressEvent(self, event) -> None:  # noqa: N802 (Qt 命名)
        if event.button() == Qt.LeftButton:
            self._drag_offset = (
                event.globalPosition().toPoint() - self._window.frameGeometry().topLeft()
            )
            event.accept()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._drag_offset is not None and event.buttons() & Qt.LeftButton:
            self._window.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._drag_offset = None
        event.accept()


class MainWindow(QWidget):
    def __init__(self, config: Config) -> None:
        super().__init__()
        self.config = config
        # 无边框 + 自绘标题栏，避免系统亮色标题栏压在深色界面顶上
        self.setWindowFlag(Qt.FramelessWindowHint, True)
        self.images: list[Path] = []
        self.index = -1           # 当前显示的图片下标，-1 表示还没设过
        self.resume_index = 0     # 从配置里恢复的起始位置
        self._last_scan = 0.0
        self._current_image: Path | None = None
        self.tray = None          # 由 main.py 挂上，这里只做弱引用
        self._title_bar_done = False   # 深色标题栏只设一次

        self.scheduler = RotationScheduler(self)
        self.scheduler.due.connect(self.switch_next)
        self.scheduler.remainingChanged.connect(self._update_countdown)

        self._build_ui()
        self._apply_config()
        self.reload_images(silent=True)

    # ------------------------------------------------------------------ UI
    def _card(self, title: str) -> tuple[QFrame, QVBoxLayout]:
        """统一的卡片容器：深色底、细边框、圆角，内部竖排。"""
        card = QFrame(self)
        card.setObjectName("Card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 11, 14, 13)
        layout.setSpacing(8)
        if title:
            label = QLabel(title, card)
            label.setObjectName("CardTitle")
            layout.addWidget(label)
        return card, layout

    def _build_ui(self) -> None:
        self.setWindowTitle("桌面壁纸切换器")
        self.setMinimumWidth(420)
        icon = app_icon()
        if not icon.isNull():
            self.setWindowIcon(icon)

        # --- 卡片一：文件夹 ---
        card_folder, folder_box = self._card("壁纸文件夹")
        self.edit_folder = QLineEdit(card_folder)
        self.edit_folder.setReadOnly(True)
        self.edit_folder.setPlaceholderText("还没有选择文件夹")
        self.btn_browse = QPushButton("选择…", card_folder)
        self.btn_browse.setToolTip("选择一个本地文件夹作为壁纸来源")
        self.btn_browse.clicked.connect(self.choose_folder)

        folder_row = QHBoxLayout()
        folder_row.setSpacing(8)
        folder_row.addWidget(self.edit_folder, 1)
        folder_row.addWidget(self.btn_browse)
        folder_box.addLayout(folder_row)

        self.lbl_count = QLabel("已载入 0 张图片", card_folder)
        self.lbl_count.setObjectName("CountValue")
        self.chk_recursive = QCheckBox("包含子文件夹", card_folder)
        self.chk_recursive.toggled.connect(self._on_recursive_changed)
        count_row = QHBoxLayout()
        count_row.addWidget(self.lbl_count)
        count_row.addStretch(1)
        count_row.addWidget(self.chk_recursive)
        folder_box.addLayout(count_row)

        # --- 卡片二：轮换设置 ---
        card_settings, settings_box = self._card("轮换设置")
        self.spin_interval = QSpinBox(card_settings)
        self.spin_interval.setRange(1, 1440)
        self.spin_interval.setSuffix(" 分钟")
        self.spin_interval.valueChanged.connect(self._on_interval_changed)

        self.combo_style = QComboBox(card_settings)
        for key in STYLES:
            self.combo_style.addItem(STYLE_LABELS[key], key)
        self.combo_style.currentIndexChanged.connect(self._on_style_changed)

        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(10)
        grid.addWidget(QLabel("切换间隔", card_settings), 0, 0)
        grid.addWidget(self.spin_interval, 0, 1)
        grid.addWidget(QLabel("填充方式", card_settings), 1, 0)
        grid.addWidget(self.combo_style, 1, 1)
        grid.setColumnStretch(1, 1)
        settings_box.addLayout(grid)

        self.btn_toggle = QPushButton("开始轮换", card_settings)
        self.btn_toggle.setObjectName("Primary")
        self.btn_toggle.clicked.connect(self.toggle_rotation)
        self.btn_next = QPushButton("下一张", card_settings)
        self.btn_next.clicked.connect(self.switch_next)
        action_row = QHBoxLayout()
        action_row.setSpacing(10)
        action_row.addWidget(self.btn_toggle, 2)
        action_row.addWidget(self.btn_next, 1)
        settings_box.addLayout(action_row)

        # --- 卡片三：运行状态（左边当前图，右边倒计时，省一行高度） ---
        card_status, status_box = self._card("运行状态")
        self.lbl_current = QLabel("当前：—", card_status)
        self.lbl_current.setObjectName("CurrentName")
        self.lbl_current.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.lbl_current.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)

        self.lbl_countdown = QLabel("—", card_status)
        self.lbl_countdown.setObjectName("Countdown")
        self.lbl_countdown.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.lbl_countdown.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        caption = QLabel("下次切换", card_status)
        caption.setObjectName("CardTitle")
        caption.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        countdown_box = QVBoxLayout()
        countdown_box.setSpacing(0)
        countdown_box.addWidget(caption)
        countdown_box.addWidget(self.lbl_countdown)

        status_row = QHBoxLayout()
        status_row.setSpacing(12)
        status_row.addWidget(self.lbl_current, 1)
        status_row.addLayout(countdown_box)
        status_box.addLayout(status_row)

        # --- 卡片四：日志 ---
        card_log, log_box_layout = self._card("日志")
        self.log_box = QPlainTextEdit(card_log)
        self.log_box.setReadOnly(True)
        self.log_box.setMaximumBlockCount(200)
        self.log_box.setPlaceholderText("运行日志会显示在这里")
        self.log_box.setMinimumHeight(96)
        log_box_layout.addWidget(self.log_box)

        # 内容装在一个容器里，外面套滚动区：小屏幕（1280×720）也能正常用
        content = QWidget(self)
        content.setObjectName("Content")
        root = QVBoxLayout(content)
        root.setContentsMargins(14, 14, 14, 12)
        root.setSpacing(8)
        root.addWidget(card_folder)
        root.addWidget(card_settings)
        root.addWidget(card_status)
        root.addWidget(card_log, 1)

        scroll = QScrollArea(self)
        scroll.setObjectName("Root")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(content)

        # 外框 + 自绘标题栏 + 右下角拖拽缩放
        frame = QFrame(self)
        frame.setObjectName("Window")
        inner = QVBoxLayout(frame)
        inner.setContentsMargins(1, 1, 1, 1)
        inner.setSpacing(0)
        inner.addWidget(TitleBar(self))
        inner.addWidget(scroll, 1)

        grip_row = QHBoxLayout()
        grip_row.setContentsMargins(0, 0, 2, 2)
        grip_row.addStretch(1)
        grip_row.addWidget(QSizeGrip(frame), 0, Qt.AlignRight | Qt.AlignBottom)
        inner.addLayout(grip_row)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(frame)

        self._fit_to_screen()

    def _fit_to_screen(self) -> None:
        """默认尺寸不能超过可用屏幕，否则在 1280×720 加缩放的机器上会溢出屏幕。

        用 availableGeometry 拿的是逻辑像素，已经扣掉任务栏，跨缩放比都成立。
        内容超出时由外层 QScrollArea 出竖向滚动条，窗口本身不会被撑出屏幕。
        """
        screen = self.screen() or QApplication.primaryScreen()
        if screen is None:
            self.resize(620, 660)
            return
        avail = screen.availableGeometry()
        width = min(640, max(420, avail.width() - 80))
        height = min(700, max(420, avail.height() - 70))
        self.resize(width, height)
        self.move(
            avail.x() + max(0, (avail.width() - width) // 2),
            avail.y() + max(0, (avail.height() - height) // 3),
        )

    # -------------------------------------------------------------- 配置回填
    def _apply_config(self) -> None:
        self.edit_folder.setText(self.config.folder)
        self.spin_interval.setValue(max(1, int(self.config.interval_minutes)))
        idx = self.combo_style.findData(self.config.style)
        if idx >= 0:
            self.combo_style.setCurrentIndex(idx)
        self.chk_recursive.setChecked(bool(self.config.recursive))

    # -------------------------------------------------------------- 文件夹
    def choose_folder(self) -> None:
        start_dir = self.config.folder or str(Path.home())
        folder = QFileDialog.getExistingDirectory(self, "选择壁纸文件夹", start_dir)
        if not folder:
            return
        self.config.folder = folder
        self.config.last_path = ""   # 换文件夹就从头开始
        self.config.save()
        self.edit_folder.setText(folder)
        self.reload_images()

    def reload_images(self, silent: bool = False) -> None:
        if not self.config.folder:
            self.images = []
            self._update_count_label()
            return
        try:
            self.images = scanner.scan_folder(Path(self.config.folder), self.config.recursive)
        except (NotADirectoryError, OSError) as exc:
            self.images = []
            self.log(f"扫描文件夹失败：{exc}")
            self._update_count_label()
            return

        self._last_scan = time.monotonic()
        self.resume_index = scanner.find_resume_index(self.images, self.config.last_path)
        if self.index >= len(self.images):
            self.index = -1
        self._update_count_label()
        if not silent:
            self.log(f"扫描完成，可用图片 {len(self.images)} 张")
        if not self.images:
            self.log("这个文件夹里没有可用的图片（支持 jpg/jpeg/png/bmp）")

    def _update_count_label(self) -> None:
        self.lbl_count.setText(f"已载入 {len(self.images)} 张图片")

    # -------------------------------------------------------------- 轮换控制
    def toggle_rotation(self) -> None:
        if self.scheduler.is_running:
            self.scheduler.pause()
            self.btn_toggle.setText("继续轮换")
            self.log("已暂停")
            return

        # 从暂停恢复时不再重复切图，直接接着倒计时
        if self.scheduler.interval_seconds > 0 and self.index >= 0:
            self.scheduler.resume()
            self.btn_toggle.setText("暂停轮换")
            self.log("继续轮换")
            return

        self.start_rotation()

    def start_rotation(self) -> None:
        if not self.images:
            QMessageBox.information(self, "还没有图片", "请先选择一个包含图片的文件夹。")
            return
        self.config.save()
        if self.switch_next():
            self.scheduler.start(self.spin_interval.value() * 60)
            self.btn_toggle.setText("暂停轮换")
            self.log(f"开始轮换，每 {self.spin_interval.value()} 分钟切换一张")

    def switch_next(self) -> bool:
        """切到下一张；坏图自动跳过，整轮都失败就停下来。"""
        # 文件夹内容可能变了，隔一段时间重扫一次
        if self.config.folder and time.monotonic() - self._last_scan > RESCAN_INTERVAL:
            self.reload_images(silent=True)

        if not self.images:
            self.log("没有可用图片，无法切换")
            return False

        total = len(self.images)
        start = self.resume_index if self.index < 0 else scanner.next_index(self.index, total)
        candidates = [(start + offset) % total for offset in range(total)]

        for idx in candidates:
            image = self.images[idx]
            try:
                used = set_desktop(image, self.config.style)
            except (OSError, RuntimeError, ValueError, FileNotFoundError) as exc:
                self.log(f"跳过 {image.name}：{exc}")
                continue

            self.index = idx
            self._current_image = image
            self.config.last_path = str(image)
            self.config.save()

            self.lbl_current.setText(f"当前：{image.name}")
            note = "" if used == image else "（已转换并缩放）"
            self.log(f"已切换：{image.name}{note}")
            if self.scheduler.is_running:
                self.scheduler.trigger_now()
            return True

        self.log("这一轮所有图片都设置失败，已停止轮换")
        self.scheduler.stop()
        self.btn_toggle.setText("开始轮换")
        return False

    # -------------------------------------------------------------- 参数变化
    def _on_interval_changed(self, minutes: int) -> None:
        self.config.interval_minutes = int(minutes)
        self.config.save()
        if self.scheduler.is_running:
            self.scheduler.start(minutes * 60)
            self.log(f"间隔改为 {minutes} 分钟，倒计时重新开始")

    def _on_style_changed(self) -> None:
        style = self.combo_style.currentData()
        self.config.style = style
        self.config.save()
        try:
            apply_style(style)
        except RuntimeError as exc:
            self.log(f"设置填充方式失败：{exc}")
            return
        # 填充方式要重设一次壁纸才会立即生效
        if self._current_image:
            try:
                set_desktop(self._current_image, style)
                self.log(f"填充方式改为：{self.combo_style.currentText()}")
            except (OSError, RuntimeError, ValueError) as exc:
                self.log(f"重新应用壁纸失败：{exc}")
        else:
            self.log(f"填充方式改为：{self.combo_style.currentText()}")

    def _on_recursive_changed(self, checked: bool) -> None:
        self.config.recursive = bool(checked)
        self.config.save()
        self.reload_images()

    # -------------------------------------------------------------- 状态/日志
    def _update_countdown(self, seconds: int) -> None:
        if seconds < 0:
            self.lbl_countdown.setText("—")
            return
        self.lbl_countdown.setText(f"{seconds // 60:02d}:{seconds % 60:02d}")

    def log(self, message: str) -> None:
        self.log_box.appendPlainText(f"[{time.strftime('%H:%M:%S')}] {message}")

    # -------------------------------------------------------------- 生命周期
    def attach_tray(self, tray) -> None:
        self.tray = tray

    def showEvent(self, event) -> None:  # noqa: N802 (Qt 命名)
        super().showEvent(event)
        if not self._title_bar_done:
            self._title_bar_done = True
            apply_dark_title_bar(self)

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 (Qt 命名)
        # 有托盘且允许最小化时，关闭按钮只隐藏窗口，轮换继续跑
        if self.tray is not None and self.config.minimize_to_tray:
            event.ignore()
            self.hide()
            self.tray.showMessage(
                "壁纸切换器仍在运行", "程序已最小化到托盘，右键图标可以退出。"
            )
            return
        self.shutdown()
        event.accept()

    def shutdown(self) -> None:
        self.scheduler.stop()
        self.config.save()
