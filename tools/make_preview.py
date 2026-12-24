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
    # 造一份"正在轮换"的状态，让预览图能看出真实运行时的样子
    hero = ROOT / "wallpapers" / "05-电影-风暴黑沙滩.jpg"
    if not hero.exists():
        candidates = sorted((ROOT / "wallpapers").glob("*.jpg"))
        hero = candidates[0] if candidates else None
    if hero is not None:
        window.preview.set_image(hero)
        window.lbl_current.setText(hero.name)
    window.lbl_countdown.setText("14:52")
    window.lbl_dot.show()
    window.btn_toggle.setText("暂停轮换")
    window.log("扫描完成，可用图片 %d 张" % len(window.images))
    window.log("已切换：%s" % (hero.name if hero else "—"))
    window.show()
    app.processEvents()

    if "--log" in sys.argv:          # 渲染"日志展开"状态，方便核对
        window.toggle_log()
        app.processEvents()

    window.grab().save(str(out))
    print(f"已输出：{out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
