# -*- coding: utf-8 -*-
"""轮换定时器。

不用 QTimer 累加计数，而是每次 tick 拿单调时钟和"到期时间点"比：
电脑休眠、系统卡顿、被其它程序抢占之后，恢复时能立刻补上，不会越跑越飘。
"""

from __future__ import annotations

import time

from PySide6.QtCore import QObject, QTimer, Signal

# QTimer 的 tick 常比设定时间早到几毫秒（实测 1 秒间隔会落在 0.999 秒），
# 不留这点宽限期的话，每次都要白等一个周期才触发。对壁纸轮换来说早 100 毫秒无所谓。
CLOCK_GRACE = 0.1


class RotationScheduler(QObject):
    """每秒打一次卡，到点了发 due 信号；具体换哪张图由调用方决定。"""

    due = Signal()
    remainingChanged = Signal(int)  # 剩余秒数；未运行时发 -1

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._on_tick)

        self._interval = 0.0        # 间隔秒数
        self._deadline = 0.0        # 下次到期的时间点（time.monotonic）
        self._paused_left = 0.0     # 暂停时剩下的秒数
        self._running = False

    # ---------- 状态查询 ----------
    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def interval_seconds(self) -> float:
        return self._interval

    def remaining_seconds(self) -> int:
        if not self._running:
            return -1
        return max(0, int(self._deadline - time.monotonic()))

    # ---------- 控制 ----------
    def start(self, interval_seconds: int) -> None:
        """开始轮换；已在运行则按新间隔重新计时。"""
        self._interval = max(1.0, float(interval_seconds))
        self._deadline = time.monotonic() + self._interval
        self._paused_left = 0.0
        self._running = True
        self._timer.start()
        self.remainingChanged.emit(self.remaining_seconds())

    def stop(self) -> None:
        self._running = False
        self._paused_left = 0.0
        self._timer.stop()
        self.remainingChanged.emit(-1)

    def pause(self) -> None:
        """暂停：把剩余时间存下来，恢复时接着走，而不是重新计时。"""
        if not self._running:
            return
        self._paused_left = max(0.0, self._deadline - time.monotonic())
        self._running = False
        self._timer.stop()
        self.remainingChanged.emit(-1)

    def resume(self) -> None:
        if self._running or self._interval <= 0:
            return
        left = self._paused_left or self._interval
        self._deadline = time.monotonic() + left
        self._running = True
        self._timer.start()
        self.remainingChanged.emit(self.remaining_seconds())

    def trigger_now(self) -> None:
        """手动切一张后重置倒计时，避免刚手动切完马上又自动切。"""
        if self._running:
            self._deadline = time.monotonic() + self._interval
            self.remainingChanged.emit(self.remaining_seconds())

    # ---------- 内部 ----------
    def _on_tick(self) -> None:
        now = time.monotonic()
        if now + CLOCK_GRACE < self._deadline:
            self.remainingChanged.emit(self.remaining_seconds())
            return

        # 先推进到期点：即使切换本身耗时很久，也不会在同一秒里连发多次
        self._deadline += self._interval
        while self._deadline <= now:  # 休眠醒来时跳过错过的整周期，只补一次
            self._deadline += self._interval
        self.remainingChanged.emit(self.remaining_seconds())
        self.due.emit()
