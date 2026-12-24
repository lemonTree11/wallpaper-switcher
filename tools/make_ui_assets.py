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


def tray_mark(path: Path, size: int = 64) -> None:
    """托盘专用图标：透明底 + 实心金色山形。

    16×16 的托盘位里，细线稿会糊成一团，实心剪影才认得出，所以单独画一版。
    """
    s = size * SCALE
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    gold = (222, 172, 78, 255)

    def poly(pts):
        draw.polygon([(x * s, y * s) for x, y in pts], fill=gold)

    # 后峰（矮一点，靠右）
    poly([(0.44, 0.40), (0.82, 0.82), (0.14, 0.82)])
    # 前峰（高，靠左），和后面那座交叠成山脊
    poly([(0.38, 0.28), (0.70, 0.82), (0.06, 0.82)])
    # 右上角一轮小太阳，和主图标呼应
    cx, cy, r = 0.82 * s, 0.20 * s, 0.085 * s
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=gold)
    img.resize((size, size), Image.LANCZOS).save(path)


def window_glyph(path: Path, kind: str, size: int = 12, color=(214, 219, 226)) -> None:
    """自绘标题栏的最小化 / 关闭字形（用文字符号会有字体缺字风险，干脆画）。"""
    s = size * SCALE
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    ink = color + (255,)
    if kind == "min":
        h = max(2, int(s * 0.09))
        draw.line([(s * 0.22, s * 0.52), (s * 0.78, s * 0.52)], fill=ink, width=h)
    elif kind == "close":
        h = max(2, int(s * 0.09))
        pad = s * 0.26
        draw.line([(pad, pad), (s - pad, s - pad)], fill=ink, width=h)
        draw.line([(s - pad, pad), (pad, s - pad)], fill=ink, width=h)
    img.resize((size, size), Image.LANCZOS).save(path)


def check_mark(path: Path, size: int = 12, color=(25, 17, 6)) -> None:
    """勾选框里的对勾。深琥珀底上要压深色勾，才看得出"已开启"。"""
    s = size * SCALE
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    stroke = max(2, int(s * 0.13))
    pts = [(s * 0.24, s * 0.52), (s * 0.44, s * 0.70), (s * 0.78, s * 0.32)]
    draw.line(pts, fill=color + (255,), width=stroke, joint="curve")
    img.resize((size, size), Image.LANCZOS).save(path)


def main() -> int:
    ASSETS.mkdir(parents=True, exist_ok=True)
    chevron(ASSETS / "chevron_down.png", COLORS["muted"], 24, 24)
    chevron(ASSETS / "chevron_down_hover.png", COLORS["bright"], 24, 24)
    triangle(ASSETS / "spin_up.png", COLORS["muted"], up=True)
    triangle(ASSETS / "spin_down.png", COLORS["muted"], up=False)
    tray_mark(ASSETS / "tray.png")
    window_glyph(ASSETS / "win_min.png", "min")
    window_glyph(ASSETS / "win_close.png", "close")
    check_mark(ASSETS / "check.png")
    names = ("chevron_down", "chevron_down_hover", "spin_up", "spin_down",
             "tray", "win_min", "win_close", "check")
    for name in names:
        p = ASSETS / f"{name}.png"
        print(f"{p.name}: {p.stat().st_size} B")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
