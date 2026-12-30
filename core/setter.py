# -*- coding: utf-8 -*-
"""设置壁纸的底层能力：改填充方式、调 Win32 接口、图片预处理。

M1 的命令行脚本用的就是这套逻辑，这里抽成模块给 GUI 复用。
"""

from __future__ import annotations

import ctypes
import hashlib
import os
import sys
import tempfile
import time
from ctypes import wintypes
from pathlib import Path

SPI_SETDESKWALLPAPER = 0x0014
SPIF_UPDATEINIFILE = 0x01
SPIF_SENDCHANGE = 0x02

DESKTOP_REG_PATH = r"Control Panel\Desktop"
SM_CXSCREEN = 0
SM_CYSCREEN = 1

DEFAULT_STYLE = "fill"

# 填充方式 -> (WallpaperStyle, TileWallpaper)，数值是 Windows 桌面壁纸的约定
STYLES: dict[str, tuple[str, str]] = {
    "fill": ("10", "0"),
    "fit": ("6", "0"),
    "stretch": ("2", "0"),
    "center": ("0", "0"),
    "tile": ("0", "1"),
    "span": ("22", "0"),
}

# 界面上给人看的中文名
STYLE_LABELS: dict[str, str] = {
    "fill": "填充（裁剪铺满）",
    "fit": "适应（完整显示）",
    "stretch": "拉伸（会变形）",
    "center": "居中（原始尺寸）",
    "tile": "平铺（重复拼接）",
    "span": "跨屏（多显示器横跨）",
}

# 扩展名 -> 文件头魔数，用于识别改名的假图片
EXPECTED_MAGIC = {
    ".jpg": b"\xff\xd8\xff",
    ".jpeg": b"\xff\xd8\xff",
    ".png": b"\x89PNG\r\n\x1a\n",
    ".bmp": b"BM",
}

if sys.platform != "win32":  # pragma: no cover
    raise RuntimeError("本项目依赖 Windows 桌面 API，只能在 Windows 上运行。")

user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.SystemParametersInfoW.argtypes = [
    wintypes.UINT,
    wintypes.UINT,
    wintypes.LPCWSTR,  # W 版本才能正确处理中文路径
    wintypes.UINT,
]
user32.SystemParametersInfoW.restype = wintypes.BOOL
user32.GetSystemMetrics.argtypes = [ctypes.c_int]
user32.GetSystemMetrics.restype = ctypes.c_int

try:
    import winreg
except ImportError:  # pragma: no cover
    winreg = None


def default_cache_dir() -> Path:
    """转换后的临时图放这里，避免污染用户自己的图片目录。"""
    base = os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()
    return Path(base) / "WallpaperSwitcher" / "cache"


def apply_style(style: str) -> None:
    """写注册表控制填充方式；必须在设置壁纸之前调用。"""
    if style not in STYLES:
        raise ValueError(f"未知的填充方式：{style}")
    wallpaper_style, tile = STYLES[style]
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, DESKTOP_REG_PATH, 0, winreg.KEY_SET_VALUE
        ) as key:
            winreg.SetValueEx(key, "WallpaperStyle", 0, winreg.REG_SZ, wallpaper_style)
            winreg.SetValueEx(key, "TileWallpaper", 0, winreg.REG_SZ, tile)
    except OSError as exc:
        raise RuntimeError(f"写注册表失败（填充方式无法设置）：{exc}") from exc


def read_head(path: Path, size: int = 8) -> bytes:
    with path.open("rb") as fh:
        return fh.read(size)


def check_basic(image: Path) -> None:
    if not image.exists():
        raise FileNotFoundError(f"图片不存在：{image}")
    if not image.is_file():
        raise ValueError(f"这不是一个文件：{image}")
    if image.stat().st_size == 0:
        raise ValueError(f"文件是空的（0 字节）：{image}")


def needs_conversion(image: Path) -> bool:
    """扩展名 Windows 不认，或文件头与扩展名不符，都需要先转换。"""
    expected = EXPECTED_MAGIC.get(image.suffix.lower())
    if expected is None:
        return True
    return not read_head(image).startswith(expected)


def convert_to_jpg(image: Path, cache_dir: Path) -> Path:
    """转成标准 JPG，并把超大图缩到屏幕尺寸，避免切换时卡顿或占满内存。

    同一张源图只要没改过就直接复用缓存里的那份（顺便 touch 一下记录"最近用过"），
    不然每次切到这张都要重新解码、缩放、存盘，图多的时候会明显卡。
    """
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

    if target.exists():
        try:
            # 源图没被改过（缓存比源图新）就复用，省掉一次解码 + 缩放 + 写盘
            if target.stat().st_mtime >= image.stat().st_mtime:
                os.utime(target, None)
                return target
        except OSError:
            pass  # 时间戳读不到就当缓存不可信，下面重新转

    screen_w = user32.GetSystemMetrics(SM_CXSCREEN)
    screen_h = user32.GetSystemMetrics(SM_CYSCREEN)

    try:
        with Image.open(image) as im:
            im = im.convert("RGB")
            if screen_w > 0 and screen_h > 0:
                im.thumbnail((screen_w, screen_h), Image.LANCZOS)
            im.save(target, "JPEG", quality=92, optimize=True)
    except OSError as exc:
        raise RuntimeError(f"这张图损坏或格式异常，读不出来：{exc}") from exc

    return target


def prune_cache(cache_dir: Path | None = None, max_age_days: int = 60) -> int:
    """清掉长时间没被用过的转换缓存（源图删了、换了一批图之后留下的垃圾）。

    判定依据是文件的修改时间：prepare_image 复用缓存时会刷新时间戳，
    所以"很久没被碰过"就等于"很久没被当过壁纸"，删了下次用会重新转，不会出错。
    """
    folder = cache_dir or default_cache_dir()
    if not folder.is_dir():
        return 0

    deadline = time.time() - max_age_days * 86400
    removed = 0
    for item in folder.glob("*.jpg"):
        try:
            if item.is_file() and item.stat().st_mtime < deadline:
                item.unlink()
                removed += 1
        except OSError:
            continue  # 正被占用或权限不足，下次启动再清
    return removed


def prepare_image(image: Path, cache_dir: Path | None = None) -> Path:
    """返回真正要交给系统的图片路径（可能是缓存里转换好的那份）。"""
    check_basic(image)
    if needs_conversion(image):
        return convert_to_jpg(image, cache_dir or default_cache_dir())
    return image


def set_wallpaper(image: Path) -> None:
    """调用 Windows 原生接口设置壁纸，失败时抛异常。"""
    ok = user32.SystemParametersInfoW(
        SPI_SETDESKWALLPAPER,
        0,
        str(image),
        SPIF_UPDATEINIFILE | SPIF_SENDCHANGE,
    )
    if not ok:
        err = ctypes.get_last_error()
        raise OSError(f"设置壁纸失败（错误码 {err}）：{ctypes.FormatError(err)}")


def set_desktop(image: Path, style: str = DEFAULT_STYLE, cache_dir: Path | None = None) -> Path:
    """一步到位：设填充方式 + 预处理 + 设置壁纸，返回实际使用的图片路径。"""
    final_image = prepare_image(image, cache_dir)
    apply_style(style)
    set_wallpaper(final_image)
    return final_image
