# -*- coding: utf-8 -*-
"""M2 冒烟测试：扫描、续播、定时器、配置、界面装配。

运行：
    .venv\\Scripts\\python.exe tests\\smoke_test.py

注意：这里用 offscreen 平台跑界面，并把 set_desktop 换成假函数，
所以测试过程不会真的改你的桌面壁纸。
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # 无窗口环境也能测界面

from PIL import Image  # noqa: E402
from PySide6.QtCore import QEventLoop, QTimer  # noqa: F401,E402  (Qt 事件循环由测试按需取用)
from PySide6.QtWidgets import QApplication  # noqa: E402

from core import config as config_mod  # noqa: E402
from core import autostart, scanner, single_instance  # noqa: E402
from core.config import Config  # noqa: E402
from core.scheduler import RotationScheduler  # noqa: E402
from core import setter  # noqa: E402
import ui.main_window as mw_mod  # noqa: E402

PASSED: list[str] = []
FAILED: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    if condition:
        PASSED.append(name)
        print(f"[PASS] {name} {detail}")
    else:
        FAILED.append(name)
        print(f"[FAIL] {name} {detail}")


def make_fixture(folder: Path) -> None:
    """造一批有代表性的图片：正常图、需要转换的图、坏图、干扰文件。"""
    Image.new("RGB", (64, 48), (200, 30, 30)).save(folder / "a.jpg")
    Image.new("RGB", (64, 48), (30, 200, 30)).save(folder / "b.png")
    Image.new("RGB", (64, 48), (30, 30, 200)).save(folder / "c.bmp")
    Image.new("RGB", (64, 48), (120, 120, 30)).save(folder / "d.webp")  # Windows 不认
    (folder / "fake.png").write_bytes((folder / "a.jpg").read_bytes())  # 改名的假 png
    (folder / "empty.jpg").write_bytes(b"")                            # 0 字节
    (folder / "note.txt").write_text("not an image", encoding="utf-8")  # 非图片
    (folder / ".hidden.jpg").write_bytes((folder / "a.jpg").read_bytes())  # 隐藏文件


def test_scanner(folder: Path) -> list[Path]:
    images = scanner.scan_folder(folder)
    names = [p.name for p in images]
    check("扫描只收支持格式", names == ["a.jpg", "b.png", "c.bmp", "fake.png"], str(names))
    check("跳过空文件/非图片/隐藏文件",
          all(n not in names for n in ("empty.jpg", "note.txt", ".hidden.jpg")))

    kept = [p.name for p in scanner.scan_folder(folder, exclude={str(folder / "a.jpg")})]
    check("排除名单里的图不会进列表", kept == ["b.png", "c.bmp", "fake.png"], str(kept))

    upper = [p.name for p in scanner.scan_folder(
        folder, exclude={str(folder / "A.JPG").upper()})]
    check("排除名单大小写不同也能生效", "a.jpg" not in upper, str(upper))
    return images


def test_resume(images: list[Path]) -> None:
    check("按上次文件名续播", scanner.find_resume_index(images, "b.png") == 1)
    check("上次的图被删了就从头开始",
          scanner.find_resume_index(images, "gone.png") == 0)
    check("顺序轮换到头回到 0", scanner.next_index(len(images) - 1, len(images)) == 0)
    check("第一张再往回退到最后一张",
          scanner.prev_index(0, len(images)) == len(images) - 1)


def test_conversion(folder: Path, cache: Path) -> None:
    check("识别改名的假 png", setter.needs_conversion(folder / "fake.png") is True)
    check("正常 jpg 不需要转换", setter.needs_conversion(folder / "a.jpg") is False)
    check("webp 需要转换", setter.needs_conversion(folder / "d.webp") is True)

    converted = setter.prepare_image(folder / "d.webp", cache)
    check("webp 转成了 jpg",
          converted.suffix == ".jpg" and converted.exists() and converted.stat().st_size > 0,
          str(converted.name))

    first_mtime = converted.stat().st_mtime
    time.sleep(0.05)
    again = setter.prepare_image(folder / "d.webp", cache)
    check("同一张图第二次直接复用缓存",
          again == converted and again.stat().st_mtime > first_mtime,
          f"{first_mtime} -> {again.stat().st_mtime}")

    # 源图改过（时间戳更新）就应该重新转，不能拿着旧缓存糊弄
    future = time.time() + 60
    os.utime(folder / "d.webp", (future, future))
    rebuilt = setter.prepare_image(folder / "d.webp", cache)
    check("源图比缓存新时会重新转换", rebuilt.stat().st_mtime > first_mtime)

    stale = cache / "old_00000000.jpg"
    stale.write_bytes(b"\xff\xd8\xff" + b"x" * 32)
    long_ago = time.time() - 90 * 86400
    os.utime(stale, (long_ago, long_ago))
    fresh = cache / "keep_11111111.jpg"
    fresh.write_bytes(b"\xff\xd8\xff" + b"x" * 32)
    removed = setter.prune_cache(cache, max_age_days=60)
    check("很久没用的缓存被清掉", removed >= 1 and not stale.exists(), f"清掉 {removed} 个")
    check("还在用的缓存不会动", fresh.exists())

    try:
        setter.prepare_image(folder / "empty.jpg", cache)
        check("空文件应该报错", False)
    except ValueError:
        check("空文件被拦下", True)


def test_single_instance() -> None:
    key = "WallpaperSwitcher-test-single"
    server = single_instance.try_become_primary(key)
    check("第一个实例能拿到主控权", server is not None)
    check("第二个实例不会成为主控", single_instance.try_become_primary(key) is None)

    shown: list[int] = []
    single_instance.attach(server, lambda: shown.append(1))
    single_instance.try_become_primary(key)          # 模拟用户又双击了一次
    for _ in range(20):                              # 等事件循环把连接处理掉
        QApplication.instance().processEvents()
        time.sleep(0.02)
    check("重复启动会把主窗口亮出来", bool(shown), f"收到 {len(shown)} 次")

    server.close()
    from PySide6.QtNetwork import QLocalServer
    QLocalServer.removeServer(key)



def test_config(tmp: Path) -> None:
    path = tmp / "config.json"
    cfg = Config(folder=str(tmp), interval_minutes=7, style="fit", last_path="x.jpg")
    cfg.save(path)
    loaded = Config.load(path)
    check("配置存了能读回来",
          loaded.interval_minutes == 7 and loaded.style == "fit" and loaded.last_path == "x.jpg")

    cfg.order = "random"
    cfg.save(path)
    check("轮换方式能存下来", Config.load(path).order == "random")

    path.write_text("{ 坏掉的 json", encoding="utf-8")
    fallback = Config.load(path)
    check("配置损坏时回落到默认值", fallback.interval_minutes == 30 and fallback.style == "fill")
    check("轮换方式默认是顺序", fallback.order == "sequential")


def test_random_order() -> None:
    order = scanner.random_order(5, skip=2)
    check("随机候选里不含当前这张", 2 not in order, str(order))
    check("随机候选覆盖其余所有下标", sorted(order) == [0, 1, 3, 4], str(order))
    check("图只有一张时随机也不挑自己", scanner.random_order(1, skip=0) == [])


def test_autostart(tmp: Path) -> None:
    key = r"Software\WallpaperSwitcherTest\Run"
    autostart.disable(key_path=key)
    check("测试键初始状态是关闭", not autostart.is_enabled(key_path=key))

    cmd = autostart.enable(key_path=key)
    check("写注册表后能读到已开启", autostart.is_enabled(key_path=key))
    check("启动命令带 --tray", cmd.endswith("--tray") and "main.py" in cmd, cmd)

    autostart.disable(key_path=key)
    check("关掉后注册表里没有这条了", not autostart.is_enabled(key_path=key))
    autostart.disable(key_path=key)  # 重复关闭不该抛错
    check("重复关闭是安全的", not autostart.is_enabled(key_path=key))


def test_scheduler(app: QApplication) -> None:
    """用假时钟逐帧推进：不依赖真实时间，跑得快也不会因为机器忙而偶发失败。"""

    class FakeClock:
        def __init__(self, now: float) -> None:
            self.now = now

        def monotonic(self) -> float:
            return self.now

    import core.scheduler as sched_mod  # 只替换这个模块里的 time，不碰全局

    real_time = sched_mod.time
    clock = FakeClock(1000.0)
    sched_mod.time = clock
    try:
        scheduler = RotationScheduler()
        hits: list[float] = []
        scheduler.due.connect(lambda: hits.append(clock.now))

        scheduler.start(1)
        check("启动后处于运行状态", scheduler.is_running)
        check("刚启动时剩余时间就是满额", scheduler.remaining_seconds() == 1,
              str(scheduler.remaining_seconds()))

        clock.now = 1000.5
        scheduler._on_tick()
        check("没到点不触发", hits == [], str(hits))

        clock.now = 1001.05
        scheduler._on_tick()
        check("到点触发一次", len(hits) == 1, str(hits))

        clock.now = 1002.1
        scheduler._on_tick()
        check("下一个周期继续触发", len(hits) == 2, str(hits))

        clock.now += 3600              # 模拟合上盖子睡了两小时
        scheduler._on_tick()
        check("休眠醒来只补一次、不会连发", len(hits) == 3, str(hits))

        scheduler.pause()
        check("暂停后不再运行且剩余时间为 -1",
              not scheduler.is_running and scheduler.remaining_seconds() == -1)

        clock.now += 600               # 暂停期间时间照走
        scheduler.resume()
        check("恢复后接着剩余时间跑，不重新计时",
              scheduler.is_running and 0 <= scheduler.remaining_seconds() <= 1,
              str(scheduler.remaining_seconds()))

        scheduler.trigger_now()
        check("手动切图后倒计时重置为满额", scheduler.remaining_seconds() == 1,
              str(scheduler.remaining_seconds()))

        scheduler.stop()
        check("停止后归零", not scheduler.is_running)
    finally:
        sched_mod.time = real_time


def test_window(app: QApplication, folder: Path, tmp: Path) -> None:
    calls: list[tuple[str, str]] = []

    def fake_set_desktop(image: Path, style: str = "fill", cache_dir=None) -> Path:
        calls.append((image.name, style))
        return image

    mw_mod.set_desktop = fake_set_desktop  # 拦住真实改壁纸，只记录调用

    cfg = Config(folder=str(folder), interval_minutes=1, style="fill")
    window = mw_mod.MainWindow(cfg)
    check("界面载入了图片数量", "4" in window.lbl_count.text(), window.lbl_count.text())

    ok = window.switch_next()
    check("下一张能切成功并记录调用", ok and calls and calls[-1][0] == "a.jpg", str(calls[-1:]))

    window.switch_next()
    check("第二次切到第二张", calls[-1][0] == "b.png", str(calls[-1:]))

    ok = window.switch_prev()
    check("上一张能退回第一张", ok and calls[-1][0] == "a.jpg", str(calls[-1:]))

    window.switch_prev()
    check("在第一张上再往回退会绕到最后一张",
          calls[-1][0] == "fake.png", str(calls[-1:]))

    check("已移除子文件夹开关", not hasattr(window, "chk_recursive"))

    window._on_style_changed()
    check("改填充方式会重新应用到当前图",
          len(calls) >= 3 and calls[-1][1] == cfg.style, str(calls[-1:]))

    window.start_rotation()
    check("开始轮换后按钮变暂停", "暂停" in window.btn_toggle.text(), window.btn_toggle.text())
    check("开始轮换后定时器在跑", window.scheduler.is_running)
    check("倒计时文案已更新", ":" in window.lbl_countdown.text(), window.lbl_countdown.text())

    window.toggle_rotation()
    check("再点一次变成暂停状态",
          not window.scheduler.is_running and "继续" in window.btn_toggle.text())

    # 换文件夹后随机来一张：不能空着，也不能停在"还没有设置壁纸"
    picked = window.pick_random()
    check("随机挑一张能成功应用",
          picked and window._current_image is not None and calls[-1][0] in
          {p.name for p in window.images}, str(calls[-1:]))
    check("随机后文件名不再是空提示", "还没有" not in window.lbl_current.text(),
          window.lbl_current.text())

    # 日志折叠：按钮位置不能跳（窗口向上长、底边钉住）
    from PySide6.QtCore import QPoint

    window.show()          # 得真有窗口几何，才谈得上"底边钉住"
    app.processEvents()
    height_before = window.height()
    before = window.btn_log.mapToGlobal(QPoint(0, 0)).y()
    window.toggle_log()
    app.processEvents()
    after = window.btn_log.mapToGlobal(QPoint(0, 0)).y()
    check("展开日志后按钮还在同一位置", before == after, f"{before} -> {after}")
    window.toggle_log()
    app.processEvents()
    check("收起日志后高度还原", window.height() == height_before, str(window.height()))

    # 下拉列表要整个落在窗口里
    combo = window.combo_style
    combo.showPopup()
    app.processEvents()
    popup = combo.view().window()
    win_top = window.mapToGlobal(QPoint(0, 0)).y()
    popup_bottom = popup.pos().y() - win_top + popup.height()
    check("下拉列表不超出窗口下边界", popup_bottom <= window.height(),
          f"{popup_bottom} <= {window.height()}")
    combo.hidePopup()

    # M3：随机轮换 + 两个开关
    check("设置卡片里有轮换方式下拉", window.combo_order.count() == 2)
    window.combo_order.setCurrentIndex(window.combo_order.findData("random"))
    check("切到随机后配置记下来了", cfg.order == "random" and window._history == [])

    seen = {window.index}
    window.switch_next()
    check("随机切换不会停在原图", window.index not in seen,
          f"index={window.index}, 之前={seen}")
    previous = window.index
    window.switch_next()
    check("连续两次随机通常换到别的图", window.index != previous)

    window.switch_prev()
    check("随机模式的上一张能回到刚才那张", window.index == previous,
          f"{window.index} vs {previous}")

    window.chk_autorotate.click()
    check("启动即轮换开关写进配置", cfg.auto_start is True)
    window.chk_autorotate.click()
    check("再点一次关掉", cfg.auto_start is False)

    # M4：不看这张（排除名单）
    window.combo_order.setCurrentIndex(window.combo_order.findData("sequential"))
    all_names = {p.name for p in window.images}
    dropped = window._current_image.name
    window.exclude_current()
    left = {p.name for p in window.images}
    check("被排除的图从列表里消失", dropped not in left, f"{dropped} / {sorted(left)}")
    check("排除后自动换成别的图",
          window._current_image is not None and window._current_image.name != dropped,
          window._current_image.name if window._current_image else "None")
    check("排除名单写进配置",
          any(Path(p).name == dropped for p in cfg.excluded), str(cfg.excluded))

    window.restore_excluded()
    check("恢复后图片全回来", {p.name for p in window.images} == all_names)
    check("恢复后名单清空", cfg.excluded == [])

    window.shutdown()
    window.deleteLater()


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp_name:
        tmp = Path(tmp_name)
        fixture = tmp / "pics"
        fixture.mkdir()
        cache = tmp / "cache"
        make_fixture(fixture)

        # 让 Config.save() 写到临时目录，别碰用户真实配置
        config_mod.CONFIG_FILE = tmp / "config.json"

        app = QApplication.instance() or QApplication(sys.argv)

        images = test_scanner(fixture)
        test_resume(images)
        test_conversion(fixture, cache)
        test_config(tmp)
        test_random_order()
        test_autostart(tmp)
        test_single_instance()
        test_scheduler(app)
        test_window(app, fixture, tmp)

    print("\n" + "=" * 46)
    print(f"通过 {len(PASSED)} 项，失败 {len(FAILED)} 项")
    if FAILED:
        print("失败项：" + "、".join(FAILED))
    return 0 if not FAILED else 1


if __name__ == "__main__":
    sys.exit(main())
