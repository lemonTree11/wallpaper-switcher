# -*- coding: utf-8 -*-
"""单实例保护：同一时间只允许一个壁纸切换器在跑。

为什么不用全局互斥量：互斥量只能判断"有没有另一个实例"，
没法把"把你窗口亮出来"这个动作传达给已经在跑的那个。
这里用 QLocalServer（Windows 上是命名管道），第二个实例发一条消息就退出。
"""

from __future__ import annotations

from PySide6.QtNetwork import QLocalServer, QLocalSocket

KEY = "WallpaperSwitcher-single-9b3f2c"
MSG_SHOW = b"show"
CONNECT_TIMEOUT_MS = 400


def try_become_primary(key: str = KEY) -> QLocalServer | None:
    """抢主控权：拿到 QLocalServer 说明自己是唯一实例，返回 None 说明已有实例在跑。"""
    probe = QLocalSocket()
    probe.connectToServer(key)
    if probe.waitForConnected(CONNECT_TIMEOUT_MS):
        # 已有实例：让它把窗口亮出来，然后自己安静退出
        probe.write(MSG_SHOW)
        probe.flush()
        probe.waitForBytesWritten(CONNECT_TIMEOUT_MS)
        probe.disconnectFromServer()
        return None

    # 上一个实例可能是崩溃退出的，管道名会残留，先清掉再监听
    QLocalServer.removeServer(key)
    server = QLocalServer()
    if not server.listen(key):
        return None
    return server


def attach(server: QLocalServer, on_show) -> None:
    """有新实例来敲门时：把它的消息读干净，再把主窗口亮出来。"""

    def handle() -> None:
        while server.hasPendingConnections():
            conn = server.nextPendingConnection()
            if conn is None:
                continue
            try:
                conn.waitForReadyRead(50)
                conn.readAll()
            except (OSError, RuntimeError):
                pass
            conn.disconnectFromServer()
            conn.deleteLater()
        on_show()

    server.newConnection.connect(handle)
