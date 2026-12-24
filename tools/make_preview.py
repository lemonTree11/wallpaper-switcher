# -*- coding: utf-8 -*-
"""把主窗口离屏渲染成 PNG，用作 README 预览图。不会真的修改桌面壁纸。

用法：.venv\\Scripts\\python.exe tools\\make_preview.py docs\\preview.png
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # 无窗口渲染

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication  # noqa: E402

from core.config import Config  # noqa: E402
from ui.main_window import MainWindow  # noqa: E402


def main() -> int:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "docs" / "preview.png"
    out.parent.mkdir(parents=True, exist_ok=True)

    app = QApplication(sys.argv[:1])
    # 用系统自带壁纸目录做样例，只扫描不切换
    sample = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Web" / "Wallpaper" / "Theme1"
    config = Config(folder=str(sample) if sample.is_dir() else "", interval_minutes=15)

    window = MainWindow(config)
    window.resize(600, 560)
    window.show()
    app.processEvents()

    window.grab().save(str(out))
    print(f"已输出：{out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
