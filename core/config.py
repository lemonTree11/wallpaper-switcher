# -*- coding: utf-8 -*-
"""配置读写：存到 %APPDATA%\\WallpaperSwitcher\\config.json，不污染用户目录。"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

CONFIG_DIR = Path(os.environ.get("APPDATA") or Path.home()) / "WallpaperSwitcher"
CONFIG_FILE = CONFIG_DIR / "config.json"


@dataclass
class Config:
    folder: str = ""              # 壁纸文件夹
    interval_minutes: int = 30    # 切换间隔（分钟）
    style: str = "fill"           # 填充方式，见 core.setter.STYLES
    order: str = "sequential"     # 轮换方式：sequential 顺序 / random 随机
    last_path: str = ""           # 上次播放到的图片，用于续播
    excluded: list[str] = field(default_factory=list)  # 明确不想再看到的图片（完整路径）
    auto_start: bool = False      # 启动后自动开始轮换
    minimize_to_tray: bool = True # 点关闭按钮时最小化到托盘而不是退出

    # ---------- 读写 ----------
    @classmethod
    def load(cls, path: Path | None = None) -> "Config":
        target = path or CONFIG_FILE
        if not target.exists():
            return cls()
        try:
            raw = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            # 配置坏了不该让程序起不来，直接用默认值覆盖
            return cls()
        known = {f.name for f in fields(cls)}
        data = {k: v for k, v in raw.items() if k in known}
        # 排除名单必须是字符串列表，手工改坏的 JSON 不该让扫描直接崩
        if not isinstance(data.get("excluded", []), list):
            data["excluded"] = []
        return cls(**data)

    def save(self, path: Path | None = None) -> None:
        target = path or CONFIG_FILE
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(".json.tmp")
        tmp.write_text(
            json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8"
        )
        # 先写临时文件再替换，避免断电/崩溃留下半个 JSON
        os.replace(tmp, target)
