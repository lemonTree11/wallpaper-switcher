# -*- coding: utf-8 -*-
"""M2 主窗口：选文件夹、设间隔、开始/暂停、手动切下一张、托盘常驻。"""

from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core import scanner
from core.config import Config
from core.scheduler import RotationScheduler
from core.setter import STYLE_LABELS, STYLES, apply_style, set_desktop

# 文件夹内容可能在别处被增删，每隔一段时间重新扫一遍
RESCAN_INTERVAL = 300


class MainWindow(QWidget):
    def __init__(self, config: Config) -> None:
        super().__init__()
        self.config = config
        self.images: list[Path] = []
        self.index = -1           # 当前显示的图片下标，-1 表示还没设过
        self.resume_index = 0     # 从配置里恢复的起始位置
        self._last_scan = 0.0
        self._current_image: Path | None = None
        self.tray = None          # 由 main.py 挂上，这里只做弱引用

        self.scheduler = RotationScheduler(self)
        self.scheduler.due.connect(self.switch_next)
        self.scheduler.remainingChanged.connect(self._update_countdown)

        self._build_ui()
        self._apply_config()
        self.reload_images(silent=True)

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        self.setWindowTitle("桌面壁纸切换器 · M2")
        self.resize(560, 520)

        # --- 文件夹 ---
        self.edit_folder = QLineEdit(self)
        self.edit_folder.setReadOnly(True)
        self.edit_folder.setPlaceholderText("还没有选择文件夹")
        self.btn_browse = QPushButton("选择文件夹…", self)
        self.btn_browse.clicked.connect(self.choose_folder)

        folder_row = QHBoxLayout()
        folder_row.addWidget(self.edit_folder, 1)
        folder_row.addWidget(self.btn_browse)

        # --- 参数 ---
        self.spin_interval = QSpinBox(self)
        self.spin_interval.setRange(1, 1440)
        self.spin_interval.setSuffix(" 分钟")
        self.spin_interval.valueChanged.connect(self._on_interval_changed)

        self.combo_style = QComboBox(self)
        for key in STYLES:
            self.combo_style.addItem(STYLE_LABELS[key], key)
        self.combo_style.currentIndexChanged.connect(self._on_style_changed)

        self.chk_recursive = QCheckBox("包含子文件夹", self)
        self.chk_recursive.toggled.connect(self._on_recursive_changed)

        form = QFormLayout()
        form.addRow("切换间隔", self.spin_interval)
        form.addRow("填充方式", self.combo_style)
        form.addRow("", self.chk_recursive)

        # --- 操作按钮 ---
        self.btn_toggle = QPushButton("开始轮换", self)
        self.btn_toggle.clicked.connect(self.toggle_rotation)
        self.btn_next = QPushButton("下一张", self)
        self.btn_next.clicked.connect(self.switch_next)

        btn_row = QHBoxLayout()
        btn_row.addWidget(self.btn_toggle)
        btn_row.addWidget(self.btn_next)

        # --- 状态 ---
        self.lbl_count = QLabel("已载入 0 张图片", self)
        self.lbl_current = QLabel("当前：—", self)
        self.lbl_countdown = QLabel("下次切换：未开始", self)
        for label in (self.lbl_count, self.lbl_current, self.lbl_countdown):
            label.setTextInteractionFlags(Qt.TextSelectableByMouse)

        # --- 日志 ---
        self.log_box = QPlainTextEdit(self)
        self.log_box.setReadOnly(True)
        self.log_box.setMaximumBlockCount(200)
        self.log_box.setPlaceholderText("运行日志")

        box_settings = QGroupBox("壁纸来源与参数", self)
        box_layout = QVBoxLayout(box_settings)
        box_layout.addLayout(folder_row)
        box_layout.addLayout(form)

        box_status = QGroupBox("运行状态", self)
        status_layout = QVBoxLayout(box_status)
        status_layout.addWidget(self.lbl_count)
        status_layout.addWidget(self.lbl_current)
        status_layout.addWidget(self.lbl_countdown)
        status_layout.addLayout(btn_row)

        root = QVBoxLayout(self)
        root.addWidget(box_settings)
        root.addWidget(box_status)
        root.addWidget(QLabel("日志", self))
        root.addWidget(self.log_box, 1)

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
            self.lbl_countdown.setText("下次切换：未开始")
            return
        self.lbl_countdown.setText(f"下次切换：{seconds // 60:02d}:{seconds % 60:02d}")

    def log(self, message: str) -> None:
        self.log_box.appendPlainText(f"[{time.strftime('%H:%M:%S')}] {message}")

    # -------------------------------------------------------------- 生命周期
    def attach_tray(self, tray) -> None:
        self.tray = tray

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
