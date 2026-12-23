# 桌面壁纸切换器（Wallpaper Switcher）

一个用 Python 写的 Windows 桌面壁纸自动切换工具，目标是做成常驻托盘的轻量小软件：选一个文件夹，按间隔自动换壁纸，支持填充方式控制、开机自启和多显示器。

> 当前进度：**M1 已完成** —— 核心切换能力（命令行版）已跑通，GUI 与托盘在 M2 开发中。

## 为什么做这个

Windows 自带的壁纸轮换只能在「设置 → 个性化 → 背景 → 幻灯片放映」里用，不能指定多个文件夹、不能按时间段分组、也不能随手「收藏 / 排除」某张图。这个项目就是把这些细节补上，同时作为一个 Python + Win32 的练手项目。

## 当前功能（M1）

- 把任意图片设为桌面壁纸（jpg / jpeg / png / bmp）
- 6 种填充方式：填充、适应、拉伸、居中、平铺、跨屏
- 图片校验：文件不存在、空文件、扩展名与真实格式不符（改了后缀的假图片）都会被拦下并给出中文提示
- 格式兼容：webp / heic 等 Windows 不原生支持的格式，装了 Pillow 后自动转成 JPG 再设置
- 大图预处理：超过屏幕尺寸的图片会先等比缩小再设置，避免切换时卡顿和内存暴涨
- `--check` 干跑模式：只做校验和预处理，不真正修改桌面，方便调试

## 环境要求

- Windows 10 / 11（依赖 Win32 桌面 API，不支持 macOS / Linux）
- Python 3.9+（开发环境使用 3.13）
- Pillow 为**可选**依赖，仅在需要格式转换 / 缩放大图时用到

```bash
python -m pip install pillow   # 可选
```

## 使用方法

```bash
# 用默认「填充」方式设置壁纸
python wallpaper_m1.py "D:\pics\a.jpg"

# 指定填充方式
python wallpaper_m1.py "D:\pics\a.png" --style center

# 只校验、不修改桌面
python wallpaper_m1.py "D:\pics\a.jpg" --check

# 查看所有填充方式
python wallpaper_m1.py --list-styles
```

路径建议始终加英文双引号，中文目录名和带空格的路径都不会出问题。

### 填充方式对照

| 参数 | 注册表 WallpaperStyle / TileWallpaper | 效果 |
|---|---|---|
| `fill` | `10` / `0` | 等比放大后裁剪，铺满无黑边（默认） |
| `fit` | `6` / `0` | 等比缩放完整显示，可能留黑边 |
| `stretch` | `2` / `0` | 强行拉满，比例会变形 |
| `center` | `0` / `0` | 按原图尺寸居中，四周留白 |
| `tile` | `0` / `1` | 原图尺寸重复平铺 |
| `span` | `22` / `0` | 一张图横跨多个显示器（Win8+） |

## 工作原理

整个应用的核心只有一个系统调用，剩下的都是工程细节：

1. **改填充方式**：写 `HKCU\Control Panel\Desktop` 下的 `WallpaperStyle` 和 `TileWallpaper`
2. **设置壁纸**：调用 `user32.SystemParametersInfoW(SPI_SETDESKWALLPAPER, 0, 图片路径, SPIF_UPDATEINIFILE | SPIF_SENDCHANGE)`，用 `W` 版本才能正确处理中文路径
3. **图片预处理**：读文件头魔数判断真实格式，必要时用 Pillow 转 JPG 并缩放到屏幕分辨率

这些操作都在当前用户权限内完成，**不需要管理员权限**。

## 项目结构

```
wallpaper-app/
├─ wallpaper_m1.py     # M1 核心脚本：校验 + 预处理 + 设置壁纸
├─ README.md
└─ .gitignore
```

M2 之后会拆成 `core/`（setter、scanner、scheduler）、`ui/`（tray、main_window）两部分。

## 路线图

- [x] **M1** 核心切换能力（命令行版）
- [ ] **M2** PySide6 图形界面 + 托盘常驻 + 定时自动切换
- [ ] **M3** 多文件夹轮换、收藏 / 排除、历史记录、开机自启
- [ ] **M4** 在线壁纸源、缩略图预览、PyInstaller 打包成单个 exe

## 已知限制

- 只支持 Windows；多显示器独立壁纸需要 M4 阶段改用 COM 接口 `IDesktopWallpaper`
- 当前为顺序轮换，随机模式在 M2 实现
- 锁屏、远程桌面会话下切换会失效，属系统行为
- 在线壁纸源需遵守各站点的 API 使用条款，公开分发时注意图片版权

## 开发环境

```bash
python -m venv .venv
.venv\Scripts\activate
python -m pip install pillow
python wallpaper_m1.py --list-styles   # 冒烟测试
```
