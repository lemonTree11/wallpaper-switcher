# -*- coding: utf-8 -*-
"""程序入口：初始化 Qt、加载配置、挂载托盘、按需自动开始轮换。

用法：
    python main.py            # 正常启动，显示主窗口
    python main.py --tray     # 启动后只留在托盘
"""

from __future__ import annotations

import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QSystemTrayIcon

from core import setter, single_instance
from core.config import Config
from ui.main_window import MainWindow
from ui.theme import apply_theme
from ui.tray import TrayIcon


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("桌面壁纸切换器")
    app.setApplicationDisplayName("桌面壁纸切换器")
    apply_theme(app)  # 深色主题 + 字体 + 应用图标
    # 关掉主窗口不等于退出程序，托盘还要继续跑
    app.setQuitOnLastWindowClosed(False)

    # 已经有实例在跑就不再开第二个：否则两个定时器抢着换壁纸、互相覆盖配置
    instance_server = single_instance.try_become_primary()
    if instance_server is None:
        return 0

    config = Config.load()
    window = MainWindow(config)

    if QSystemTrayIcon.isSystemTrayAvailable():
        tray = TrayIcon(window)
        tray.show()
        window.attach_tray(tray)
    else:
        # 没有系统托盘的环境（部分远程桌面/精简系统）就退化成普通窗口程序
        config.minimize_to_tray = False
        window.log("系统托盘不可用，关闭窗口即退出程序")

    def show_window() -> None:
        if window.tray is not None:
            window.tray.show_window()
            return
        window.show()
        window.setWindowState(window.windowState() & ~Qt.WindowState.WindowMinimized)
        window.activateWindow()
        window.raise_()

    single_instance.attach(instance_server, show_window)

    # 顺手清掉很久没被用过的转换缓存，免得越攒越多
    try:
        removed = setter.prune_cache()
    except OSError:
        removed = 0
    if removed:
        window.log(f"清理了 {removed} 个很久没用的转换缓存")

    if "--tray" in sys.argv:
        window.hide()
        if window.tray:
            window.tray.showMessage("壁纸切换器已启动", "程序在托盘中运行。")
    else:
        window.show()

    if config.auto_start and config.folder and window.images:
        window.start_rotation()

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
