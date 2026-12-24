# -*- coding: utf-8 -*-
"""生成界面用的小图标（下拉箭头、微调箭头）。

QSS 里不能画三角形，只能用图片，所以这些小箭头先画成 PNG 放进 assets/。
颜色和主题里的 MUTED 保持一致；改主题配色时可以重跑本脚本。

用法：.venv\\Scripts\\python.exe tools\\make_ui_assets.py
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
SCALE = 4  # 先按 4 倍画再缩小，边缘更顺滑

COLORS = {
    "muted": (152, 161, 176),   # #98a1b0，和 theme.MUTED 一致
    "bright": (232, 235, 240),  # #e8ebf0，悬停时用
}


def chevron(path: Path, color: tuple[int, int, int], width: int, height: int, size: int = 12) -> None:
    """画一个向下的 V 形箭头（12×12 逻辑像素）。"""
    w, h = size * SCALE, size * SCALE
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    cx, cy = w / 2, h / 2
    half = w * 0.30
    stroke = max(2, int(w * 0.10))
    draw.line([(cx - half, cy - half * 0.45), (cx, cy + half * 0.55)], fill=color + (255,), width=stroke)
    draw.line([(cx + half, cy - half * 0.45), (cx, cy + half * 0.55)], fill=color + (255,), width=stroke)
    img = img.resize((width, height), Image.LANCZOS)
    img.save(path)


def triangle(path: Path, color: tuple[int, int, int], up: bool, size: int = 8) -> None:
    """画微调按钮用之字形（8×8 逻辑像素）。"""
    s = size * SCALE
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    pad = s * 0.18
    if up:
        pts = [(s / 2, pad), (s - pad, s - pad), (pad, s - pad)]
    else:
        pts = [(s / 2, s - pad), (s - pad, pad), (pad, pad)]
    draw.polygon(pts, fill=color + (255,))
    img = img.resize((size * 2, size * 2), Image.LANCZOS)
    img.save(path)


def main() -> int:
    ASSETS.mkdir(parents=True, exist_ok=True)
    chevron(ASSETS / "chevron_down.png", COLORS["muted"], 24, 24)
    chevron(ASSETS / "chevron_down_hover.png", COLORS["bright"], 24, 24)
    triangle(ASSETS / "spin_up.png", COLORS["muted"], up=True)
    triangle(ASSETS / "spin_down.png", COLORS["muted"], up=False)
    for name in ("chevron_down", "chevron_down_hover", "spin_up", "spin_down"):
        p = ASSETS / f"{name}.png"
        print(f"{p.name}: {p.stat().st_size} B")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
