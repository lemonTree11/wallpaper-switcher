# -*- coding: utf-8 -*-
"""M2 主窗口：选文件夹、设间隔、开始/暂停、手动切下一张、托盘常驻。"""

from __future__ import annotations

import random
import subprocess
import time
from pathlib import Path

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QAction, QColor, QCloseEvent, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QMenu,
    QPushButton,
    QScrollArea,
    QSizeGrip,
    QSizePolicy,
    QSpinBox,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from core import autostart, scanner
from core.config import Config
from core.scheduler import RotationScheduler
from core.setter import STYLE_LABELS, STYLES, apply_style, set_desktop
from ui.theme import app_icon, apply_dark_title_bar, asset_icon

# 文件夹内容可能在别处被增删，每隔一段时间重新扫一遍
RESCAN_INTERVAL = 300


class StyleCombo(QComboBox):
    """填充方式下拉框：列表整个收在窗口里，下面放不下就向上翻。

    Qt 默认只看屏幕有没有空间，桌面够大它就一路往下铺，
    列表尾巴会甩到这个 440×350 的小窗口外面，看着像界面破了。
    """

    def showPopup(self) -> None:  # noqa: N802 (Qt 命名)
        super().showPopup()
        popup = self.view().window()
        host = self.window()
        host_top = host.mapToGlobal(host.rect().topLeft()).y()
        host_bottom = host_top + host.height()
        combo_bottom = self.mapToGlobal(self.rect().bottomLeft()).y()

        if combo_bottom + popup.height() <= host_bottom:
            return
        # 向上翻：列表底边贴住控件底边，再夹回窗口内
        top = combo_bottom - popup.height()
        top = max(host_top + 6, top)
        top = min(top, host_bottom - popup.height() - 6)
        popup.move(popup.x(), top)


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


class Preview(QFrame):
    """当前壁纸缩略图。

    QSS 的圆角裁不掉 QLabel 里的 pixmap（只有背景会圆），所以自己 draw：
    缩略图按短边裁切居中，看起来像一格电影画面。
    """

    def __init__(self, width: int, height: int, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("Preview")
        self.setFixedSize(width, height)
        self.setToolTip("双击可在资源管理器里定位这张图")
        self._pix: QPixmap | None = None
        self.on_double_click = None      # 由主窗口挂上，避免这里反向依赖
        self.on_context_menu = None      # 右键菜单也交给主窗口建

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802 (Qt 命名)
        if callable(self.on_double_click):
            self.on_double_click()
        event.accept()

    def contextMenuEvent(self, event) -> None:  # noqa: N802 (Qt 命名)
        if callable(self.on_context_menu):
            self.on_context_menu(event.globalPos())
        event.accept()

    def set_image(self, path) -> None:
        if path is None:
            self._pix = None
        else:
            pix = QPixmap(str(path))
            self._pix = None if pix.isNull() else pix
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt 命名)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)

        box = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(box, 7, 7)
        painter.setClipPath(path)

        if self._pix is None:
            painter.fillPath(path, QColor("#131c25"))
            painter.setPen(QColor("#5a6a78"))
            painter.drawText(self.rect(), Qt.AlignCenter, "暂无壁纸")
        else:
            # 先按目标比例裁成同样形状，再缩放，避免压扁变形
            dpr = self.devicePixelRatioF()
            tw, th = int(self.width() * dpr), int(self.height() * dpr)
            scaled = self._pix.scaled(
                tw, th, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation
            )
            if scaled.width() > tw or scaled.height() > th:
                scaled = scaled.copy(
                    (scaled.width() - tw) // 2, (scaled.height() - th) // 2, tw, th
                )
            painter.drawPixmap(self.rect(), scaled)

        painter.setClipping(False)
        painter.setPen(QColor("#243441"))
        painter.drawPath(path)
        painter.end()


class MainWindow(QWidget):
    def __init__(self, config: Config) -> None:
        super().__init__()
        self.config = config
        # 无边框 + 自绘标题栏，避免系统亮色标题栏压在深色界面顶上
        self.setWindowFlag(Qt.FramelessWindowHint, True)
        self.images: list[Path] = []
        self.index = -1           # 当前显示的图片下标，-1 表示还没设过
        self.resume_index = 0     # 从配置里恢复的起始位置
        self._history: list[int] = []  # 随机模式下看过的顺序，用来实现"上一张"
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
    def _card(self, title: str = "") -> tuple[QFrame, QVBoxLayout]:
        """统一的卡片容器：深色底、细边框、圆角，内部竖排。"""
        card = QFrame(self)
        card.setObjectName("Card")
        # 卡片按内容高度固定，多出来的空间留给折叠区，不然卡片会被拉高、内容散开
        card.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 10, 12, 11)
        layout.setSpacing(7)
        if title:
            label = QLabel(title, card)
            label.setObjectName("CardTitle")
            layout.addWidget(label)
        return card, layout

    def _build_ui(self) -> None:
        self.setWindowTitle("桌面壁纸切换器")
        self.setMinimumWidth(380)
        icon = app_icon()
        if not icon.isNull():
            self.setWindowIcon(icon)

        # --- 卡片一：当前壁纸 + 来源 ---
        card_now, now_box = self._card()

        self.preview = Preview(112, 63, card_now)
        self.preview.on_double_click = self.open_current_location
        self.preview.on_context_menu = self.show_preview_menu
        self.lbl_current = QLabel("还没有设置壁纸", card_now)
        self.lbl_current.setObjectName("CurrentName")
        self.lbl_current.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.lbl_current.setTextInteractionFlags(Qt.TextSelectableByMouse)

        self.lbl_dot = QLabel("●", card_now)
        self.lbl_dot.setObjectName("Dot")
        self.lbl_dot.setFixedWidth(9)
        self.lbl_dot.hide()
        self.lbl_next_caption = QLabel("下次切换", card_now)
        self.lbl_next_caption.setObjectName("Caption")
        self.lbl_countdown = QLabel("—", card_now)
        self.lbl_countdown.setObjectName("Countdown")
        self.lbl_countdown.setTextInteractionFlags(Qt.TextSelectableByMouse)

        countdown_row = QHBoxLayout()
        countdown_row.setSpacing(5)
        countdown_row.addWidget(self.lbl_dot)
        countdown_row.addWidget(self.lbl_next_caption)
        countdown_row.addWidget(self.lbl_countdown)
        countdown_row.addStretch(1)

        info_box = QVBoxLayout()
        info_box.setSpacing(2)
        info_box.addWidget(self.lbl_current)
        info_box.addStretch(1)
        info_box.addLayout(countdown_row)

        hero_row = QHBoxLayout()
        hero_row.setSpacing(10)
        hero_row.addWidget(self.preview)
        hero_row.addLayout(info_box, 1)
        now_box.addLayout(hero_row)

        # 来源行只显示文件夹名，完整路径放 tooltip，长路径也不会把窗口撑宽
        self.lbl_folder = QLabel("还没有选择文件夹", card_now)
        self.lbl_folder.setObjectName("FolderName")
        self.lbl_count = QLabel("0 张", card_now)
        self.lbl_count.setObjectName("Badge")
        self.lbl_count.setAlignment(Qt.AlignCenter)
        self.btn_browse = QPushButton("更换", card_now)
        self.btn_browse.setObjectName("Ghost")
        self.btn_browse.setToolTip("选择一个本地文件夹作为壁纸来源")
        self.btn_browse.clicked.connect(self.choose_folder)

        folder_row = QHBoxLayout()
        folder_row.setSpacing(8)
        folder_row.addWidget(self.lbl_folder)
        folder_row.addWidget(self.lbl_count)
        folder_row.addStretch(1)
        folder_row.addWidget(self.btn_browse)
        now_box.addLayout(folder_row)

        # --- 卡片二：轮换设置（标签在上、控件在下，窄窗口也排得开） ---
        card_settings, settings_box = self._card()
        self.spin_interval = QSpinBox(card_settings)
        self.spin_interval.setRange(1, 1440)
        self.spin_interval.setSuffix(" 分钟")
        self.spin_interval.valueChanged.connect(self._on_interval_changed)

        self.combo_style = StyleCombo(card_settings)
        for key in STYLES:
            self.combo_style.addItem(STYLE_LABELS[key], key)
        self.combo_style.currentIndexChanged.connect(self._on_style_changed)

        label_interval = QLabel("切换间隔", card_settings)
        label_interval.setObjectName("FieldLabel")
        label_style = QLabel("填充方式", card_settings)
        label_style.setObjectName("FieldLabel")

        # 轮换方式：顺序 / 随机。选项文字自己说明含义，就不再额外占一行标签
        self.combo_order = StyleCombo(card_settings)
        self.combo_order.addItem("顺序轮换", "sequential")
        self.combo_order.addItem("随机轮换", "random")
        self.combo_order.setToolTip("顺序：按文件名一张张走；随机：每次随便挑一张没看过的")
        self.combo_order.currentIndexChanged.connect(self._on_order_changed)

        # 两个开关并排：开机自启（写注册表）+ 启动即轮换（读 config.auto_start）
        self.chk_autostart = QCheckBox("开机自启", card_settings)
        self.chk_autostart.setToolTip("登录 Windows 后自动在托盘里跑起来")
        self.chk_autostart.clicked.connect(self._toggle_autostart)
        self.chk_autorotate = QCheckBox("启动即轮换", card_settings)
        self.chk_autorotate.setToolTip("程序一启动就开始自动换壁纸")
        self.chk_autorotate.clicked.connect(self._on_autorotate_toggled)

        toggles = QHBoxLayout()
        toggles.setSpacing(10)
        toggles.addWidget(self.chk_autostart)
        toggles.addWidget(self.chk_autorotate)
        toggles.addStretch(1)

        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(5)
        grid.addWidget(label_interval, 0, 0)
        grid.addWidget(label_style, 0, 1)
        grid.addWidget(self.spin_interval, 1, 0)
        grid.addWidget(self.combo_style, 1, 1)
        grid.addWidget(self.combo_order, 2, 0)
        grid.addLayout(toggles, 2, 1)
        grid.setColumnStretch(0, 2)
        grid.setColumnStretch(1, 3)
        settings_box.addLayout(grid)

        # 三个动作按使用频率排：下一张（最常用，主按钮）→ 上一张 → 开始/暂停轮换
        self.btn_next = QPushButton("下一张", card_settings)
        self.btn_next.setObjectName("Primary")
        self.btn_next.setToolTip("立即换一张，并重新开始计时")
        self.btn_next.clicked.connect(self.switch_next)
        self.btn_prev = QPushButton("上一张", card_settings)
        self.btn_prev.setToolTip("退回上一张，并重新开始计时")
        self.btn_prev.clicked.connect(self.switch_prev)
        self.btn_toggle = QPushButton("开始轮换", card_settings)
        self.btn_toggle.setToolTip("按上面的间隔自动换壁纸")
        self.btn_toggle.clicked.connect(self.toggle_rotation)

        # 位置按用户习惯：上一张在左、下一张在右（主按钮），中间放轮换开关
        action_row = QHBoxLayout()
        action_row.setSpacing(8)
        action_row.addWidget(self.btn_prev, 1)
        action_row.addWidget(self.btn_toggle, 1)
        action_row.addWidget(self.btn_next, 1)
        settings_box.addLayout(action_row)

        # --- 日志：默认折叠成一行「查看日志」，需要排查时再展开 ---
        card_log, log_box_layout = self._card()
        self.card_log = card_log
        self.log_box = QPlainTextEdit(card_log)
        self.log_box.setReadOnly(True)
        self.log_box.setMaximumBlockCount(200)
        self.log_box.setPlaceholderText("运行日志会显示在这里")
        self.log_box.setFixedHeight(120)
        log_box_layout.addWidget(self.log_box)
        card_log.hide()

        self.btn_log = QPushButton("查看日志 ▾", self)
        self.btn_log.setObjectName("Link")
        self.btn_log.setCheckable(True)
        self.btn_log.setToolTip("展开或收起运行日志")
        self.btn_log.clicked.connect(self.toggle_log)
        # 文案长短会变，宽度先按最长的那个定死，展开/收起时按钮不会左右跳
        self.btn_log.setFixedWidth(
            max(
                self.btn_log.fontMetrics().horizontalAdvance(text)
                for text in ("查看日志 ▾", "收起日志 ▴")
            )
            + 20
        )

        self.lbl_last_log = QLabel("", self)
        self.lbl_last_log.setObjectName("Caption")
        self.lbl_last_log.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.lbl_last_log.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        footer = QHBoxLayout()
        footer.setSpacing(8)
        footer.addWidget(self.btn_log)
        footer.addWidget(self.lbl_last_log, 1)
        footer.addSpacing(4)

        # 内容装在一个容器里，外面套滚动区：小屏幕（1280×720）也能正常用
        content = QWidget(self)
        content.setObjectName("Content")
        root = QVBoxLayout(content)
        root.setContentsMargins(12, 11, 12, 8)
        root.setSpacing(8)
        root.addWidget(card_now)
        root.addWidget(card_settings)
        root.addWidget(card_log)
        root.addStretch(1)
        root.addLayout(footer)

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
        """给一个"小而够用"的默认尺寸，且不超过可用屏幕。

        这是个常驻托盘的辅助工具，窗口不该抢地盘：默认约 440×470，
        在 1280×720 + 150% 缩放的机器（逻辑区只剩 1280×680）上也放得下。
        内容超出时由外层 QScrollArea 出竖向滚动条，窗口本身不会被撑出屏幕。
        """
        screen = self.screen() or QApplication.primaryScreen()
        if screen is None:
            self.resize(440, 470)
            return
        avail = screen.availableGeometry()
        width = min(440, max(360, avail.width() - 60))
        height = min(390, max(320, avail.height() - 60))
        self.resize(width, height)
        self.move(
            avail.x() + max(0, (avail.width() - width) // 2),
            avail.y() + max(0, (avail.height() - height) // 3),
        )

    # -------------------------------------------------------------- 日志折叠
    def _elide_last_log(self) -> None:
        """按实际宽度省略日志摘要，窗口拉宽拉窄都不会把字切一半。"""
        text = getattr(self, "_last_log_text", "")
        if not text:
            self.lbl_last_log.setText("")
            return
        fm = self.lbl_last_log.fontMetrics()
        width = max(40, self.lbl_last_log.width() - 6)
        self.lbl_last_log.setText(fm.elidedText(text, Qt.ElideMiddle, width))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._elide_last_log()

    def toggle_log(self) -> None:
        """折叠/展开日志区。

        窗口向上长、底边钉住不动，所以「查看日志」按钮展开前后落在同一个屏幕位置，
        连点也不会跑（往下长的话按钮会被推到底部，手感很差）。
        """
        expand = not self.card_log.isVisible()
        self.card_log.setVisible(expand)
        self.btn_log.setChecked(expand)
        self.btn_log.setText("收起日志 ▴" if expand else "查看日志 ▾")

        delta = self.card_log.sizeHint().height() + 8
        if expand:
            # 记住折叠时的高度，收起时原样还原，来回点不会越点越矮
            self._height_collapsed = self.height()
            height = self.height() + delta
        else:
            height = getattr(self, "_height_collapsed", self.height() - delta)
        height = max(300, height)

        geo = self.geometry()
        bottom = geo.bottom()
        top = bottom - height + 1
        screen = self.screen()
        if screen is not None:
            avail = screen.availableGeometry()
            # 上面放不下就退回往下长，别把窗口顶出屏幕
            if top < avail.top() + 4:
                top = avail.top() + 4
                height = min(bottom - top + 1, avail.height() - 8)
        self.setGeometry(geo.x(), top, self.width(), height)

    # -------------------------------------------------------------- 配置回填
    def _apply_config(self) -> None:
        self._refresh_folder_label()
        self.spin_interval.setValue(max(1, int(self.config.interval_minutes)))
        idx = self.combo_style.findData(self.config.style)
        if idx >= 0:
            self.combo_style.setCurrentIndex(idx)

        order_idx = self.combo_order.findData(self.config.order)
        if order_idx >= 0:
            self.combo_order.blockSignals(True)   # 回填不该触发"已改为"日志
            self.combo_order.setCurrentIndex(order_idx)
            self.combo_order.blockSignals(False)

        self.chk_autorotate.setChecked(bool(self.config.auto_start))
        # 开机启动以注册表为准，配置文件里不重复存一份状态
        self.chk_autostart.setChecked(autostart.is_enabled())

        # 上次放的那张先拿来当缩略图，重启后不至于一片空白
        last = Path(self.config.last_path) if self.config.last_path else None
        if last and last.exists() and self._current_image is None:
            self.preview.set_image(last)
            self.lbl_current.setText(last.name)
            self.lbl_current.setToolTip(str(last))
            self._current_image = last

    def open_current_location(self) -> None:
        """双击缩略图：在资源管理器里选中当前这张图。"""
        if not self._current_image:
            return
        path = Path(self._current_image)
        if not path.exists():
            self.log(f"这张图已经不在了：{path.name}")
            return
        try:
            subprocess.Popen(["explorer", "/select,", str(path)])
        except OSError as exc:
            self.log(f"打开资源管理器失败：{exc}")

    def _refresh_folder_label(self) -> None:
        folder = self.config.folder
        if not folder:
            self.lbl_folder.setText("还没有选择文件夹")
            self.lbl_folder.setToolTip("")
            return
        name = Path(folder).name or folder
        # 名字过长就截断，完整路径放 tooltip，别把"更换"按钮挤出窗口
        self.lbl_folder.setText(name if len(name) <= 16 else name[:15] + "…")
        self.lbl_folder.setToolTip(folder)

    # -------------------------------------------------------------- 文件夹
    def choose_folder(self) -> None:
        start_dir = self.config.folder or str(Path.home())
        folder = QFileDialog.getExistingDirectory(self, "选择壁纸文件夹", start_dir)
        if not folder:
            return
        self.config.folder = folder
        self.config.last_path = ""   # 换文件夹就从头开始
        self.config.save()
        self._refresh_folder_label()
        self.preview.set_image(None)
        self.lbl_current.setText("还没有设置壁纸")
        self._current_image = None
        self.index = -1
        self.reload_images()
        # 换完文件夹先随机放一张，界面不至于空着、桌面也跟着有反馈
        self.pick_random()

    def pick_random(self) -> bool:
        """从当前文件夹里随机挑一张放上去。"""
        if not self.images:
            return False
        idx = random.randrange(len(self.images))
        if not self._apply_index(idx):
            return False
        self.log(f"随机先来一张：{self.images[idx].name}")
        return True

    # -------------------------------------------------------------- 排除名单
    def excluded_count(self) -> int:
        return len(self.config.excluded)

    def exclude_current(self) -> bool:
        """把当前这张拉进黑名单：立刻换下一张，以后扫目录也会跳过它。"""
        if not self._current_image:
            self.log("还没有设置壁纸，没什么可排除的")
            return False
        target = Path(self._current_image)
        key = str(target)
        if key not in self.config.excluded:
            self.config.excluded.append(key)
        self.config.save()
        self.log(f"不再使用：{target.name}（可在右键菜单恢复）")

        self.index = -1          # 列表要重排了，下标失效
        self.reload_images(silent=True)
        if not self.images:
            self.preview.set_image(None)
            self.lbl_current.setText("没有可用图片了")
            self._current_image = None
            self.scheduler.stop()
            self.btn_toggle.setText("开始轮换")
            self._set_running_ui(False)
            self.log("这个文件夹里的图片都被排除了，点右键可恢复")
            return True
        self.switch_next()
        return True

    def restore_excluded(self) -> None:
        """清空排除名单，被"不看"过的图会重新参与轮换。"""
        count = len(self.config.excluded)
        if not count:
            self.log("没有排除过任何图片")
            return
        self.config.excluded = []
        self.config.save()
        self.reload_images(silent=True)
        self.log(f"已恢复 {count} 张之前排除的图片")

    def show_preview_menu(self, global_pos) -> None:
        """缩略图右键：不看这张 / 在资源管理器中定位 / 恢复排除的图。"""
        menu = QMenu(self)
        act_skip = QAction("不看这张", self)
        act_skip.setEnabled(bool(self._current_image))
        act_skip.triggered.connect(self.exclude_current)
        act_locate = QAction("在资源管理器中定位", self)
        act_locate.setEnabled(bool(self._current_image))
        act_locate.triggered.connect(self.open_current_location)
        act_restore = QAction(f"恢复排除的图（{self.excluded_count()}）", self)
        act_restore.setEnabled(self.excluded_count() > 0)
        act_restore.triggered.connect(self.restore_excluded)

        menu.addAction(act_skip)
        menu.addAction(act_locate)
        menu.addSeparator()
        menu.addAction(act_restore)
        menu.exec(global_pos)
        menu.deleteLater()

    def reload_images(self, silent: bool = False) -> None:
        if not self.config.folder:
            self.images = []
            self._update_count_label()
            return
        try:
            # 只扫这一层：子文件夹功能用户明确不需要，不做的更省心
            self.images = scanner.scan_folder(
                Path(self.config.folder), exclude=set(self.config.excluded)
            )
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
        self.lbl_count.setText(f"{len(self.images)} 张")
        tip = f"文件夹里可用图片 {len(self.images)} 张（jpg / jpeg / png / bmp）"
        if self.excluded_count():
            tip += f"\n另有 {self.excluded_count()} 张被你排除了，右键缩略图可恢复"
        self.lbl_count.setToolTip(tip)

    def _set_running_ui(self, running: bool) -> None:
        """运行中小圆点亮起，暂停/未开始时熄灭——比纯文字更快看懂状态。"""
        self.lbl_dot.setVisible(running)

    # -------------------------------------------------------------- 轮换控制
    def toggle_rotation(self) -> None:
        if self.scheduler.is_running:
            self.scheduler.pause()
            self.btn_toggle.setText("继续轮换")
            self._set_running_ui(False)
            self.log("已暂停")
            return

        # 从暂停恢复时不再重复切图，直接接着倒计时
        if self.scheduler.interval_seconds > 0 and self.index >= 0:
            self.scheduler.resume()
            self.btn_toggle.setText("暂停轮换")
            self._set_running_ui(True)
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
            self._set_running_ui(True)
            self.log(f"开始轮换，每 {self.spin_interval.value()} 分钟切换一张")

    def switch_next(self) -> bool:
        """切到下一张；坏图自动跳过，整轮都失败就停下来。"""
        return self._switch(1)

    def switch_prev(self) -> bool:
        """退回上一张；坏图同样自动跳过。"""
        return self._switch(-1)

    def _switch(self, direction: int) -> bool:
        # 文件夹内容可能变了，隔一段时间重扫一次
        if self.config.folder and time.monotonic() - self._last_scan > RESCAN_INTERVAL:
            self.reload_images(silent=True)

        if not self.images:
            self.log("没有可用图片，无法切换")
            return False

        if self.config.order == "random":
            return self._switch_random(direction)

        total = len(self.images)
        if self.index < 0:
            # 还没切过：前进从续播点开始，后退则先退一格
            start = self.resume_index if direction > 0 else (self.resume_index - 1) % total
        else:
            start = (self.index + direction) % total

        candidates = [(start + direction * offset) % total for offset in range(total)]

        for idx in candidates:
            if self._apply_index(idx):
                return True

        self.log("这一轮所有图片都设置失败，已停止轮换")
        self.scheduler.stop()
        self.btn_toggle.setText("开始轮换")
        self._set_running_ui(False)
        return False

    def _apply_index(self, idx: int, remember: bool = True) -> bool:
        """把第 idx 张真正设成桌面壁纸；失败返回 False 由调用方决定下一步。"""
        image = self.images[idx]
        try:
            used = set_desktop(image, self.config.style)
        except (OSError, RuntimeError, ValueError, FileNotFoundError) as exc:
            self.log(f"跳过 {image.name}：{exc}")
            return False

        # 随机模式靠这条历史实现"上一张"：记的是刚刚离开的那张，
        # 所以往回退一次正好回到刚才看的图
        if remember and self.config.order == "random" and self.index >= 0:
            if not self._history or self._history[-1] != self.index:
                self._history.append(self.index)
            del self._history[:-60]

        self.index = idx
        self._current_image = image
        self.config.last_path = str(image)
        self.config.save()

        self.lbl_current.setText(image.name)
        self.lbl_current.setToolTip(str(image))
        self.preview.set_image(image)
        note = "" if used == image else "（已转换并缩放）"
        self.log(f"已切换：{image.name}{note}")
        if self.scheduler.is_running:
            self.scheduler.trigger_now()
        return True

    def _switch_random(self, direction: int) -> bool:
        """随机模式：往前是随机挑一张没看过的，往回走历史。"""
        if direction < 0:
            # 历史里可能已经删掉的图，顺着往前找一张还在的
            while self._history:
                idx = self._history.pop()
                if idx == self.index or not (0 <= idx < len(self.images)):
                    continue
                if self._apply_index(idx, remember=False):
                    return True
            self.log("随机模式没有更早的记录，这次就随机换一张")

        for idx in scanner.random_order(len(self.images), skip=self.index):
            if self._apply_index(idx):
                return True

        self.log("这一轮所有图片都设置失败，已停止轮换")
        self.scheduler.stop()
        self.btn_toggle.setText("开始轮换")
        self._set_running_ui(False)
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

    def _on_order_changed(self) -> None:
        order = self.combo_order.currentData()
        self.config.order = order
        self.config.save()
        self._history.clear()
        self.log(f"轮换方式改为：{self.combo_order.currentText()}")

    def _on_autorotate_toggled(self) -> None:
        self.config.auto_start = self.chk_autorotate.isChecked()
        self.config.save()
        self.log("已开启：程序启动后自动开始轮换" if self.config.auto_start
                 else "已关闭：启动后不自动轮换")

    def _toggle_autostart(self) -> None:
        want = self.chk_autostart.isChecked()
        try:
            if want:
                cmd = autostart.enable()
                self.log(f"已加入开机启动：{cmd}")
            else:
                autostart.disable()
                self.log("已取消开机启动")
        except OSError as exc:
            self.log(f"设置开机启动失败：{exc}")
            # 写注册表失败就把勾去掉，别让界面显示的状态和实际不一致
            self.chk_autostart.setChecked(not want)
            return
        self.chk_autostart.setChecked(autostart.is_enabled())

    # -------------------------------------------------------------- 状态/日志
    def _update_countdown(self, seconds: int) -> None:
        if seconds < 0:
            self.lbl_countdown.setText("—")
            return
        self.lbl_countdown.setText(f"{seconds // 60:02d}:{seconds % 60:02d}")

    def log(self, message: str) -> None:
        line = f"[{time.strftime('%H:%M:%S')}] {message}"
        self.log_box.appendPlainText(line)
        # 折叠状态下也能看到最后一条，不用为了确认"刚才成功了没"去展开日志
        self._last_log_text = line
        self._elide_last_log()
        self.lbl_last_log.setToolTip(message)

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
