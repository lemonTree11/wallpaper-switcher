# 桌面壁纸切换器（Wallpaper Switcher）

一个用 Python 写的 Windows 桌面壁纸自动切换工具：选一个文件夹，按间隔自动换壁纸，支持填充方式控制、托盘常驻、记住上次播放位置。

> 当前进度：**M2 已完成** —— 图形界面 + 托盘常驻 + 定时自动切换已跑通，开机自启与多文件夹管理在 M3。

## 为什么做这个

Windows 自带的壁纸轮换只能在「设置 → 个性化 → 背景 → 幻灯片放映」里用，不能指定多个文件夹、不能按时间段分组、也不能随手「收藏 / 排除」某张图。这个项目就是把这些细节补上，同时作为一个 Python + Win32 + Qt 的练手项目。

## 当前功能

**设置壁纸（M1 起）**

- 把任意图片设为桌面壁纸（jpg / jpeg / png / bmp）
- 6 种填充方式：填充、适应、拉伸、居中、平铺、跨屏
- 图片校验：文件不存在、空文件、扩展名与真实格式不符（改了后缀的假图片）都会被拦下并给出中文提示
- 格式兼容：webp / heic 等 Windows 不原生支持的格式，自动转成 JPG 再设置
- 大图预处理：超过屏幕尺寸的图片先等比缩小，避免切换时卡顿和内存暴涨

**自动轮换（M2 新增）**

- 图形界面：选文件夹、设间隔（1–1440 分钟）、选填充方式，一键开始 / 暂停
- 定时切换：基于单调时钟的到期时间点判断，电脑休眠唤醒后自动补齐，不会越跑越飘
- 顺序轮换 + 续播：配置里记住上次播放到哪张，重启后接着放
- 托盘常驻：点关闭按钮最小化到托盘，托盘菜单可「显示主窗口 / 下一张 / 暂停 / 退出」
- 坏图自动跳过：某张图读不出来时记一条日志并跳到下一张，整轮都失败才停下
- 文件夹自动重扫：运行中每 5 分钟重扫一次，新增或删除的图片会被识别
- 日志面板：界面里直接看每一步做了什么

## 界面预览

![主界面](docs/preview.png)

深色卡片式布局，自上而下是「壁纸文件夹」（路径、已载入数量、是否含子文件夹）、「轮换设置」（间隔、填充方式、开始/下一张）、「运行状态」（当前图片 + 大号倒计时）、「日志」。

外观上做了三件事：

1. 切到 Qt 的 Fusion 绘制引擎，再用 QSS 重绘颜色、圆角、悬停态、滚动条和右键菜单——默认的 Qt 控件长得像二十年前的系统设置对话框，这是"丑"的主要来源；
2. 整窗去掉系统边框、标题栏自己画（图标 + 标题 + 最小化 + 关闭，按住可拖动）。原因是 Windows 10 1809 这类版本没法把系统标题栏染成深色（`DWMWA_USE_IMMERSIVE_DARK_MODE` 要 18985+ 才支持，1809 上调用直接失败），深色内容顶着一条白标题栏很割裂；
3. 图标全部自绘：应用图标是深色圆角方块 + 金色山峰线稿，托盘另画一版透明底实心山形（16px 下细线稿会糊成一团）。小图标由脚本生成，改配色重跑即可。

窗口内容放在滚动区里，1280×720 这类小屏也能完整操作；右下角有拖拽缩放手柄。

## 环境要求

- Windows 10 / 11（依赖 Win32 桌面 API，不支持 macOS / Linux）
- Python 3.9+（开发环境使用 3.13）
- 依赖见 `requirements.txt`：PySide6（界面）、Pillow（格式转换与缩放）

## 安装与运行

```bash
# 1. 建虚拟环境（首次）
python -m venv .venv
.venv\Scripts\activate

# 2. 装依赖
python -m pip install -r requirements.txt

# 3. 启动
python main.py            # 正常启动，显示主窗口
python main.py --tray     # 启动后只留在托盘
```

只想要命令行版本的话，`wallpaper_m1.py` 仍然可以单独用：

```bash
python wallpaper_m1.py "D:\pics\a.jpg"                  # 默认填充方式
python wallpaper_m1.py "D:\pics\a.jpg" --style center    # 指定填充方式
python wallpaper_m1.py "D:\pics\a.jpg" --check           # 只校验不生效
python wallpaper_m1.py --list-styles                     # 看所有填充方式
```

## 填充方式对照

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
4. **定时轮换**：`QTimer` 每秒打一次卡，比较 `time.monotonic()` 与到期时间点，而不是累加计数

这些操作都在当前用户权限内完成，**不需要管理员权限**。

## 项目结构

```
wallpaper-app/
├─ main.py                 # 程序入口：初始化 Qt、挂载托盘、按需自动开始
├─ wallpaper_m1.py         # M1 命令行版本（保留，方便单张调试）
├─ core/
│  ├─ setter.py            # 填充方式 + Win32 设壁纸 + 图片预处理
│  ├─ scanner.py           # 扫描文件夹、续播位置、顺序轮换
│  ├─ scheduler.py         # 轮换定时器（单调时钟，抗休眠漂移）
│  └─ config.py            # 配置读写（%APPDATA%\WallpaperSwitcher\config.json）
├─ ui/
│  ├─ main_window.py       # 主窗口、自绘标题栏与全部界面逻辑
│  ├─ theme.py             # 深色主题 QSS、应用/托盘图标、无边框窗口辅助
│  └─ tray.py              # 托盘图标与右键菜单
├─ assets/
│  ├─ app.ico / app.png    # 应用图标（多尺寸）
│  ├─ tray.png             # 托盘图标（透明底实心山形）
│  └─ *.png                # QSS 用的下拉箭头、窗口按钮字形
├─ tests/
│  └─ smoke_test.py        # 冒烟测试（offscreen 跑界面，不会真的改壁纸）
├─ tools/
│  ├─ make_ui_assets.py    # 生成箭头、窗口按钮、托盘图标
│  ├─ make_preview.py      # 离屏渲染界面截图
│  ├─ capture_window.py    # 抓真实窗口截图（含边框，用来核对渲染效果）
│  └─ publish_to_github.py # 用 REST API 建仓库/写描述/推送（本机 github.com:443 不通时用）
├─ docs/
│  └─ preview.png          # README 里的界面预览图
├─ requirements.txt
└─ README.md
```

## 测试

```bash
.venv\Scripts\python.exe tests\smoke_test.py
```

覆盖扫描过滤、续播定位、格式转换、配置读写、定时器触发、界面装配与切换调用。测试用 Qt 的 offscreen 平台运行，并把设壁纸的函数替换成假函数，所以**不会动到你真实的桌面**。

## 路线图

- [x] **M1** 核心切换能力（命令行版）
- [x] **M2** PySide6 图形界面 + 托盘常驻 + 定时自动切换 + 深色主题与自绘图标
- [ ] **M3** 收藏 / 排除、切换历史记录、开机自启、随机模式
- [ ] **M4** 在线壁纸源、缩略图预览、PyInstaller 打包成单个 exe

## 已知限制

- 只支持 Windows；多显示器独立壁纸需要 M4 阶段改用 COM 接口 `IDesktopWallpaper`
- 当前为顺序轮换，随机模式尚未实现
- 窗口用了无边框方案，所以没有 Aero Snap 分屏吸附，缩放靠右下角手柄
- 锁屏、远程桌面会话下切换会失效，属系统行为
- 在线壁纸源需遵守各站点的 API 使用条款，公开分发时注意图片版权
