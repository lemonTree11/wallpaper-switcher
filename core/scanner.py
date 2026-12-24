# -*- coding: utf-8 -*-
"""扫描壁纸文件夹、维持轮换顺序、记住上次播放位置。"""

from __future__ import annotations

import os
from pathlib import Path

# Windows 原生能直接当壁纸的格式；其它格式（webp/heic）在 setter 里靠 Pillow 转
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp"}


def scan_folder(
    folder: Path, recursive: bool = False, exclude: set[str] | None = None
) -> list[Path]:
    """按文件名排序返回可用的图片列表；跳过隐藏文件、空文件、不支持的格式和排除名单。

    exclude 里放的是文件的完整路径（用户右键"不看这张"点出来的），
    比较前统一 normcase，避免 Windows 上大小写/斜杠写法不同导致排除失效。
    """
    folder = Path(folder)
    if not folder.is_dir():
        raise NotADirectoryError(f"文件夹不存在或不可访问：{folder}")

    skipped = {os.path.normcase(str(Path(p))) for p in (exclude or ())}

    pattern = "**/*" if recursive else "*"
    images: list[Path] = []
    for item in folder.glob(pattern):
        try:
            if not item.is_file():
                continue
            if item.name.startswith("."):
                continue
            if item.suffix.lower() not in IMAGE_EXTS:
                continue
            if item.stat().st_size == 0:
                continue
            if skipped and os.path.normcase(str(item)) in skipped:
                continue
        except OSError:
            # 权限不足或文件被占用时跳过，不让一张坏文件打断整轮扫描
            continue
        images.append(item)

    # 用自然一点的名字排序，保证每次启动顺序一致（轮换顺序稳定才谈得上"记住位置"）
    images.sort(key=lambda p: (p.name.lower(), str(p).lower()))
    return images


def find_resume_index(images: list[Path], last_path: str) -> int:
    """找到上次播放到的那张图；找不到（被删/改名）就从第一张开始。"""
    if not last_path:
        return 0
    target = Path(last_path)
    for idx, item in enumerate(images):
        if item == target or item.name == target.name:
            return idx
    return 0


def next_index(current: int, total: int) -> int:
    """顺序轮换的下一步；到头回到 0。"""
    if total <= 0:
        return 0
    return (current + 1) % total


def prev_index(current: int, total: int) -> int:
    """往回退一步；到第一张后再退就绕到最后一张。"""
    if total <= 0:
        return 0
    return (current - 1) % total


def random_order(total: int, skip: int = -1) -> list[int]:
    """随机轮换的候选顺序：整轮洗牌，排除当前这张（不然可能"下一张"还是它）。

    返回的是完整候选序列而不是单个下标，调用方遇到坏图可以顺着往下试。
    """
    import random

    candidates = [i for i in range(total) if i != skip]
    random.shuffle(candidates)
    return candidates

