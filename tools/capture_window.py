# -*- coding: utf-8 -*-
"""抓真实窗口截图（含系统标题栏），用来检查实际渲染效果。

为什么不用 GetWindowRect + 截屏：进程的 DPI 感知状态、窗口阴影、多屏缩放都会让
坐标和实际像素对不上，容易截歪。这里改成让 Qt 自己报告窗口外框位置，再用
QScreen.grabWindow(0) 抓整屏后按外框裁切，比例天然正确。

用法：.venv\\Scripts\\python.exe tools\\capture_window.py 输出.png
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from core.config import Config  # noqa: E402
from ui.main_window import MainWindow  # noqa: E402
from ui.theme import apply_theme  # noqa: E402

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("window.png")


def main() -> int:
    app = QApplication(sys.argv[:1])
    apply_theme(app)

    sample = ROOT / "wallpapers"
    config = Config(folder=str(sample) if sample.is_dir() else "", interval_minutes=15)
    window = MainWindow(config)
    window.show()
    window.raise_()
    window.activateWindow()

    def shoot() -> None:
        screen = window.screen()
        geo = window.frameGeometry()
        dpr = screen.devicePixelRatio()
        print(f"屏幕可用区: {screen.availableGeometry()}")
        print(f"窗口外框: {geo}  dpr={dpr}  可视区: {screen.geometry()}")

        shot = screen.grabWindow(0)          # 整屏（含窗口边框与阴影外的桌面）
        crop = shot.copy(
            int(geo.x() * dpr), int(geo.y() * dpr),
            int(geo.width() * dpr), int(geo.height() * dpr),
        )
        OUT.parent.mkdir(parents=True, exist_ok=True)
        crop.save(str(OUT), "PNG")
        print(f"已输出 {crop.width()}x{crop.height()} → {OUT}")
        window.shutdown()
        app.quit()

    QTimer.singleShot(1500, shoot)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
