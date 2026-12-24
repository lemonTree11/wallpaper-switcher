# -*- coding: utf-8 -*-
"""开机自启：往 HKCU\\...\\CurrentVersion\\Run 里写一条启动项。

为什么用注册表而不是「启动」文件夹：注册表一条 SetValueEx 就完事，
不用管快捷方式、不用管 .lnk 解析，卸载时删值即可，也不需要管理员权限。
"""

from __future__ import annotations

import sys
import winreg
from pathlib import Path

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "WallpaperSwitcher"


def launch_command() -> str:
    """生成开机要执行的命令行。

    源码运行时用 pythonw.exe（不会弹黑框）跑 main.py --tray；
    将来打包成 exe（sys.frozen）时直接用 exe 自己。
    """
    args = "--tray"
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" {args}'

    python = Path(sys.executable)
    pythonw = python.with_name("pythonw.exe")
    exe = pythonw if pythonw.exists() else python
    script = Path(__file__).resolve().parents[1] / "main.py"
    return f'"{exe}" "{script}" {args}'


def is_enabled(key_path: str = RUN_KEY, name: str = VALUE_NAME) -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
            winreg.QueryValueEx(key, name)
            return True
    except OSError:
        return False


def enable(
    key_path: str = RUN_KEY, name: str = VALUE_NAME, command: str | None = None
) -> str:
    cmd = command or launch_command()
    with winreg.CreateKeyEx(
        winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE
    ) as key:
        winreg.SetValueEx(key, name, 0, winreg.REG_SZ, cmd)
    return cmd


def disable(key_path: str = RUN_KEY, name: str = VALUE_NAME) -> None:
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE
        ) as key:
            winreg.DeleteValue(key, name)
    except FileNotFoundError:
        pass  # 本来就没开，当作已经关掉
