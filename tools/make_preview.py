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
from ui.theme import apply_theme  # noqa: E402


def main() -> int:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "docs" / "preview.png"
    out.parent.mkdir(parents=True, exist_ok=True)

    app = QApplication(sys.argv[:1])
    apply_theme(app)

    sample = ROOT / "wallpapers"
    config = Config(folder=str(sample) if sample.is_dir() else "", interval_minutes=15)

    window = MainWindow(config)
    # 造几条真实运行过的日志，让预览图能看出日志区效果
    window.log("扫描完成，可用图片 %d 张" % len(window.images))
    window.log("已切换：01-自然-黑沙滩晨雾.jpg")
    window.lbl_current.setText("当前：01-自然-黑沙滩晨雾.jpg")
    window.lbl_countdown.setText("14:52")
    window.resize(620, 680)
    window.show()
    app.processEvents()

    window.grab().save(str(out))
    print(f"已输出：{out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
