"""节点体检助手主入口：独立 Windows 11 桌面窗口 (WebView2) + 后台巡检 + 系统托盘三灯。"""

from __future__ import annotations

import argparse
import os
import socket
import sys
import threading
import time
from pathlib import Path

# 在 pythonw.exe 或打包后的 --windowed 模式下，sys.stdout / sys.stderr 为 None，会导致 uvicorn 等库报错崩溃
if getattr(sys, "frozen", False):
    _LOG_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "NodeHealthMonitor" / "data"
else:
    _LOG_DIR = Path(__file__).resolve().parent / "data"
_LOG_DIR.mkdir(parents=True, exist_ok=True)
if sys.stdout is None:
    sys.stdout = open(_LOG_DIR / "app.log", "a", encoding="utf-8", buffering=1)
if sys.stderr is None:
    sys.stderr = open(_LOG_DIR / "app.log", "a", encoding="utf-8", buffering=1)

import uvicorn
import webview

from src.config import load_config
from src.monitor import monitor
from src.server import app
from src.tray import TrayController


def _start_web_server(port: int) -> None:
    uvicorn.run(app, host="127.0.0.1", port=port, log_config=None)


def _wait_for_port(port: int, timeout: float = 8.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.3):
                return
        except OSError:
            time.sleep(0.15)


def main() -> None:
    parser = argparse.ArgumentParser(description="节点体检助手")
    parser.add_argument("--minimized", action="store_true", help="启动后仅驻留系统托盘")
    args = parser.parse_args()

    cfg = load_config()
    port = cfg.port

    # 1. 启动本地内置 API 服务
    web_thread = threading.Thread(
        target=_start_web_server,
        args=(port,),
        name="WebServerThread",
        daemon=True,
    )
    web_thread.start()
    _wait_for_port(port)

    # 2. 启动后台巡检调度
    monitor.start()

    # 3. 创建原生桌面窗口（内置 WebView2，不打开外部浏览器）
    should_quit = False
    window = webview.create_window(
        title="节点体检助手",
        url=f"http://127.0.0.1:{port}",
        width=1140,
        height=800,
        min_size=(900, 680),
        hidden=args.minimized,
    )

    def _on_closing() -> bool:
        if should_quit:
            return True
        if load_config().minimize_to_tray:
            # 点右上角 × 时隐藏到系统托盘，不退出后台监控
            window.hide()
            return False
        # 若用户关闭了“关闭后最小化到托盘”，则彻底退出
        monitor.stop()
        try:
            tray.icon.stop()
        except Exception:
            pass
        return True

    window.events.closing += _on_closing

    def _show_window() -> None:
        try:
            window.show()
            window.restore()
        except Exception:
            pass

    def _quit_app() -> None:
        nonlocal should_quit
        should_quit = True
        monitor.stop()
        try:
            window.destroy()
        except Exception:
            pass

    # 4. 在后台线程启动系统托盘（红绿黄三灯）
    tray = TrayController(monitor, on_open_window=_show_window, on_quit_app=_quit_app)
    tray_thread = threading.Thread(target=tray.run, name="TrayThread", daemon=True)
    tray_thread.start()

    # 5. 主线程运行原生桌面窗口事件循环
    webview.start(gui="edgechromium")


if __name__ == "__main__":
    main()
