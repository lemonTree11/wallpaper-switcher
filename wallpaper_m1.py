# -*- coding: utf-8 -*-
"""
M1 阶段：Windows 桌面壁纸切换核心脚本（命令行版，零第三方依赖）

它把 M2 之后要复用的三个核心能力先跑通：
  1. 改注册表，控制壁纸的填充方式
  2. 调 SystemParametersInfoW，真正把某张图设成壁纸
  3. 壁纸图片的校验与预处理（防止 webp/超大图设上去变黑屏）

用法：
    python wallpaper_m1.py "C:\\pics\\a.jpg"                 # 默认「填充」方式
    python wallpaper_m1.py "C:\\pics\\a.png" --style center   # 指定填充方式
    python wallpaper_m1.py "C:\\pics\\a.jpg" --check          # 只校验预处理，不改桌面
    python wallpaper_m1.py --list-styles                     # 看所有填充方式

Pillow 是可选依赖，只在需要格式转换 / 缩放大图时用到：
    pip install pillow
"""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import os
import sys
import tempfile
from ctypes import wintypes
from pathlib import Path

# ---------- 常量 ----------

SPI_SETDESKWALLPAPER = 0x0014
SPIF_UPDATEINIFILE = 0x01
SPIF_SENDCHANGE = 0x02

DESKTOP_REG_PATH = r"Control Panel\Desktop"
SM_CXSCREEN = 0
SM_CYSCREEN = 1

DEFAULT_STYLE = "fill"

# 填充方式 -> (WallpaperStyle, TileWallpaper)
# 数值含义来自 Windows 桌面壁纸的注册表约定，改错会变成拉伸或留黑边
STYLES: dict[str, tuple[str, str]] = {
    "fill": ("10", "0"),     # 填充：等比放大后裁剪，铺满无黑边（最常用）
    "fit": ("6", "0"),       # 适应：等比缩放完整显示，可能留黑边
    "stretch": ("2", "0"),   # 拉伸：强行拉满，比例会变形
    "center": ("0", "0"),    # 居中：按原图尺寸居中，四周留白
    "tile": ("0", "1"),      # 平铺：原图尺寸重复铺满
    "span": ("22", "0"),     # 跨屏：一张图横跨多个显示器（Win8+）
}

# 扩展名 -> 文件头魔数，用于识别"改名不改内容"的假图片（最常见的黑屏原因）
EXPECTED_MAGIC = {
    ".jpg": b"\xff\xd8\xff",
    ".jpeg": b"\xff\xd8\xff",
    ".png": b"\x89PNG\r\n\x1a\n",
    ".bmp": b"BM",
}

# ---------- Windows API 初始化 ----------
# 非 Windows 环境直接拒绝运行，避免出现一堆看不懂的 AttributeError
if sys.platform != "win32":
    sys.exit("[ERROR] 本脚本依赖 Windows 桌面 API，只能在 Windows 上运行。")

user32 = ctypes.WinDLL("user32", use_last_error=True)  # use_last_error：失败时能拿到真实错误码
user32.SystemParametersInfoW.argtypes = [
    wintypes.UINT,      # uiAction
    wintypes.UINT,      # uiParam
    wintypes.LPCWSTR,   # pvParam（用 W 版本才能正确传中文路径）
    wintypes.UINT,      # fWinIni
]
user32.SystemParametersInfoW.restype = wintypes.BOOL
user32.GetSystemMetrics.argtypes = [ctypes.c_int]
user32.GetSystemMetrics.restype = ctypes.c_int

try:
    import winreg  # 写填充方式要用
except ImportError:  # pragma: no cover
    winreg = None


# ---------- 第 1 步：改填充方式 ----------
def apply_style(style: str) -> None:
    """把填充方式写进 HKCU\\Control Panel\\Desktop，后续设壁纸时生效。"""
    wallpaper_style, tile = STYLES[style]
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, DESKTOP_REG_PATH, 0, winreg.KEY_SET_VALUE
        ) as key:
            winreg.SetValueEx(key, "WallpaperStyle", 0, winreg.REG_SZ, wallpaper_style)
            winreg.SetValueEx(key, "TileWallpaper", 0, winreg.REG_SZ, tile)
    except OSError as exc:
        raise RuntimeError(f"写注册表失败（填充方式无法设置）：{exc}") from exc


# ---------- 第 2 步：图片校验与预处理 ----------
def read_head(path: Path, size: int = 8) -> bytes:
    with path.open("rb") as fh:
        return fh.read(size)


def check_basic(image: Path) -> None:
    """存在性、是不是文件、有没有内容、是不是空文件。"""
    if not image.exists():
        raise FileNotFoundError(f"图片不存在：{image}")
    if not image.is_file():
        raise ValueError(f"这不是一个文件：{image}")
    if image.stat().st_size == 0:
        raise ValueError(f"文件是空的（0 字节）：{image}")


def needs_conversion(image: Path) -> bool:
    """判断能否直接交给 Windows：扩展名不认识、或文件头和扩展名对不上，都要转。"""
    expected = EXPECTED_MAGIC.get(image.suffix.lower())
    if expected is None:          # webp / heic / avif 之类 Windows 原生不认
        return True
    return not read_head(image).startswith(expected)  # 改了扩展名的假 jpg


def convert_to_jpg(image: Path, cache_dir: Path) -> Path:
    """用 Pillow 转成标准 JPG，顺带把超大图缩到屏幕尺寸，避免切换时卡顿、爆内存。"""
    try:
        from PIL import Image
    except ImportError:
        raise RuntimeError(
            "这张图需要先转成 JPG/PNG 才能设为壁纸（Windows 不认这种格式）。\n"
            "请先安装 Pillow：pip install pillow"
        )

    cache_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.md5(str(image).encode("utf-8")).hexdigest()[:8]
    target = cache_dir / f"{image.stem[:24]}_{digest}.jpg"

    screen_w = user32.GetSystemMetrics(SM_CXSCREEN)
    screen_h = user32.GetSystemMetrics(SM_CYSCREEN)

    try:
        with Image.open(image) as im:
            im = im.convert("RGB")                      # 丢掉透明通道，JPEG 不支持
            if screen_w > 0 and screen_h > 0:
                im.thumbnail((screen_w, screen_h), Image.LANCZOS)  # 只缩不放，保持比例
            im.save(target, "JPEG", quality=92, optimize=True)
    except OSError as exc:
        raise RuntimeError(f"这张图损坏或格式异常，读不出来：{exc}") from exc

    return target


def prepare_image(image: Path, cache_dir: Path) -> Path:
    """返回最终要设给系统的图片路径（可能是缓存里转换好的那份）。"""
    check_basic(image)
    if needs_conversion(image):
        return convert_to_jpg(image, cache_dir)
    return image


# ---------- 第 3 步：设置壁纸 ----------
def set_wallpaper(image: Path) -> None:
    """调用 Windows 原生接口设置壁纸；失败时抛出带错误码的异常。"""
    ok = user32.SystemParametersInfoW(
        SPI_SETDESKWALLPAPER,
        0,
        str(image),
        SPIF_UPDATEINIFILE | SPIF_SENDCHANGE,  # 写入用户配置 + 广播生效
    )
    if not ok:
        err = ctypes.get_last_error()
        raise OSError(f"设置壁纸失败（错误码 {err}）：{ctypes.FormatError(err)}")


# ---------- 命令行入口 ----------
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="wallpaper_m1.py",
        description="M1：把某张图片设为 Windows 桌面壁纸，并控制填充方式。",
    )
    parser.add_argument("image", nargs="?", help="壁纸图片的路径（支持 jpg/jpeg/png/bmp）")
    parser.add_argument(
        "--style",
        choices=sorted(STYLES),
        default=DEFAULT_STYLE,
        help=f"填充方式，默认 {DEFAULT_STYLE}（填充）",
    )
    parser.add_argument("--check", action="store_true", help="只做校验和预处理，不修改桌面")
    parser.add_argument("--list-styles", action="store_true", help="列出所有填充方式")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.list_styles:
        print("支持的填充方式：")
        for name, (wall_style, tile) in STYLES.items():
            print(f"  {name:<8} WallpaperStyle={wall_style:<3} TileWallpaper={tile}")
        return 0

    if not args.image:
        print("[ERROR] 缺少图片路径。用 python wallpaper_m1.py \"图片路径\"，或 -h 看帮助。")
        return 2

    # 统一转成绝对路径：相对路径在托盘常驻、开机自启场景下最容易失效
    image = Path(args.image).expanduser().resolve()
    cache_dir = Path(
        os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()
    ) / "WallpaperM1" / "cache"

    try:
        final_image = prepare_image(image, cache_dir)
        if final_image != image:
            print(f"[INFO] 已转换并缩放为：{final_image}")

        if args.check:
            print(f"[OK] 校验通过，可以直接设为壁纸：{final_image}")
            print(f"[OK] 填充方式：{args.style}（--check 模式未实际修改桌面）")
            return 0

        apply_style(args.style)
        set_wallpaper(final_image)
    except (FileNotFoundError, ValueError, RuntimeError, OSError) as exc:
        print(f"[ERROR] {exc}")
        return 1

    print(f"[OK] 壁纸已切换：{final_image}")
    print(f"[OK] 填充方式：{args.style}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
