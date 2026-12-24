# -*- coding: utf-8 -*-
"""程序入口：初始化 Qt、加载配置、挂载托盘、按需自动开始轮换。

用法：
    python main.py            # 正常启动，显示主窗口
    python main.py --tray     # 启动后只留在托盘
"""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication, QSystemTrayIcon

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
