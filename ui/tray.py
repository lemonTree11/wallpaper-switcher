# -*- coding: utf-8 -*-
"""托盘图标与右键菜单：显示主窗口、下一张、暂停/继续、退出。"""

from __future__ import annotations

from PySide6.QtGui import QAction
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from ui.theme import tray_icon


class TrayIcon(QSystemTrayIcon):
    def __init__(self, window) -> None:
        icon = tray_icon()
        if icon.isNull():
            # 没有图标资源时退回系统图标，至少不会是一个空白托盘位
            icon = window.style().standardIcon(window.style().StandardPixmap.SP_DesktopIcon)
        super().__init__(icon, window)
        self.window = window
        self.setToolTip("桌面壁纸切换器")

        self.menu = QMenu()
        self.act_show = QAction("显示主窗口", self)
        self.act_next = QAction("下一张", self)
        self.act_prev = QAction("上一张", self)
        self.act_toggle = QAction("暂停轮换", self)
        self.act_skip = QAction("不看当前这张", self)
        self.act_restore = QAction("恢复排除的图", self)
        self.act_quit = QAction("退出", self)

        self.act_show.triggered.connect(self.show_window)
        self.act_next.triggered.connect(self._on_next)
        self.act_prev.triggered.connect(self._on_prev)
        self.act_toggle.triggered.connect(self._on_toggle)
        self.act_skip.triggered.connect(self.window.exclude_current)
        self.act_restore.triggered.connect(self.window.restore_excluded)
        self.act_quit.triggered.connect(self._on_quit)

        self.menu.addAction(self.act_show)
        self.menu.addSeparator()
        self.menu.addAction(self.act_prev)
        self.menu.addAction(self.act_next)
        self.menu.addAction(self.act_toggle)
        self.menu.addSeparator()
        self.menu.addAction(self.act_skip)
        self.menu.addAction(self.act_restore)
        self.menu.addSeparator()
        self.menu.addAction(self.act_quit)
        self.setContextMenu(self.menu)

        self.activated.connect(self._on_activated)
        # 轮换状态一变就同步菜单文案，避免显示"暂停"但实际在跑
        self.window.scheduler.remainingChanged.connect(lambda _: self.sync_toggle_text())
        self.menu.aboutToShow.connect(self.sync_toggle_text)
        self.sync_toggle_text()

    # ------------------------------------------------------------------
    def _on_activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.ActivationReason.Trigger,
                      QSystemTrayIcon.ActivationReason.DoubleClick):
            self.show_window()

    def show_window(self) -> None:
        self.window.show()
        self.window.setWindowState(
            self.window.windowState() & ~self.window.windowState().Minimized
        )
        self.window.activateWindow()
        self.window.raise_()

    def _on_next(self) -> None:
        self.window.switch_next()

    def _on_prev(self) -> None:
        self.window.switch_prev()

    def _on_toggle(self) -> None:
        self.window.toggle_rotation()
        self.sync_toggle_text()

    def _on_quit(self) -> None:
        self.window.shutdown()
        self.hide()
        QApplication.instance().quit()

    def sync_toggle_text(self) -> None:
        self.act_toggle.setText("暂停轮换" if self.window.scheduler.is_running else "继续轮换")
        count = self.window.excluded_count()
        self.act_restore.setText(f"恢复排除的图（{count}）" if count else "恢复排除的图")
        self.act_restore.setEnabled(count > 0)
