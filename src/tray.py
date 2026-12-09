"""Windows 系统托盘图标（红绿黄三灯造型）与右键交互菜单。"""

from __future__ import annotations

import sys
from typing import Any, Callable, Dict, Optional

import pystray
from PIL import Image, ImageDraw

from src.config import load_config, update_config
from src.monitor import HealthMonitor

# 兼容部分 Windows 11 环境下 pystray 调用 ChangeWindowMessageFilterEx 报 WinError 5 的问题
if sys.platform == "win32":
    try:
        from pystray._util import win32 as _pystray_win32

        _orig_cwmfe = _pystray_win32.ChangeWindowMessageFilterEx

        def _safe_cwmfe(*args, **kwargs):
            try:
                return _orig_cwmfe(*args, **kwargs)
            except PermissionError:
                return True
            except OSError:
                return True

        _pystray_win32.ChangeWindowMessageFilterEx = _safe_cwmfe
    except Exception:
        pass


def _create_tray_icon(status: str, is_checking: bool = False, style: str = "traffic_light") -> Image.Image:
    """绘制高对比度 Windows 11 风格系统托盘图标（红绿黄三灯 / 单灯）"""
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    if style == "single_dot":
        color_map = {
            "green": (16, 185, 129, 255),
            "yellow": (245, 158, 11, 255),
            "red": (239, 68, 68, 255),
        }
        fill = (148, 163, 184, 255) if is_checking else color_map.get(status, (148, 163, 184, 255))
        draw.rounded_rectangle([4, 4, 60, 60], radius=16, fill=(28, 28, 30, 245), outline=(72, 72, 78, 255), width=2)
        draw.ellipse([16, 16, 48, 48], fill=fill)
        return img

    # 放大版竖排红/黄/绿三灯信号灯：撑满 64x64 画布，任务栏中清晰醒目
    draw.rounded_rectangle(
        [8, 1, 56, 63],
        radius=16,
        fill=(24, 26, 30, 250),
        outline=(92, 96, 106, 255),
        width=2,
    )

    # 三灯中心坐标与颜色：上红、中黄、下绿（半径扩大至 9）
    lights = [
        ("red", (32, 12), (239, 68, 68, 255), (78, 36, 38, 255)),
        ("yellow", (32, 32), (250, 204, 21, 255), (82, 70, 34, 255)),
        ("green", (32, 52), (34, 197, 94, 255), (34, 74, 48, 255)),
    ]
    r = 9
    for name, (cx, cy), active_color, dim_color in lights:
        if is_checking:
            color = (175, 185, 198, 255) if name == "yellow" else dim_color
        elif status == name:
            color = active_color
            draw.ellipse([cx - r - 2, cy - r - 2, cx + r + 2, cy + r + 2], fill=(*active_color[:3], 95))
        else:
            color = dim_color
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=color)

    return img


class TrayController:
    """系统托盘控制器"""

    def __init__(
        self,
        monitor: HealthMonitor,
        on_open_window: Optional[Callable[[], None]] = None,
        on_quit_app: Optional[Callable[[], None]] = None,
    ) -> None:
        self.monitor = monitor
        self._on_open_window = on_open_window
        self._on_quit_app = on_quit_app
        self.icon: pystray.Icon | None = None

    def _open_dashboard(self, icon=None, item=None) -> None:
        if self._on_open_window:
            self._on_open_window()

    def _check_now(self, icon=None, item=None) -> None:
        self.monitor.trigger_now()

    def _toggle_pause(self, icon=None, item=None) -> None:
        cfg = load_config()
        update_config({"monitoring_paused": not cfg.monitoring_paused})
        self.refresh(self.monitor.get_snapshot())

    def _quit(self, icon=None, item=None) -> None:
        self.monitor.stop()
        if self.icon:
            self.icon.stop()
        if self._on_quit_app:
            self._on_quit_app()

    def _build_tooltip(self, snapshot: Dict[str, Any]) -> str:
        if snapshot.get("is_checking"):
            return "节点体检助手 | ⚪ 正在检测当前节点..."
        report = snapshot.get("report")
        if not report:
            return "节点体检助手 | 等待首次检测"
        status_emoji = {"green": "🟢", "yellow": "🟡", "red": "🔴"}.get(report.get("status", ""), "⚪")
        ip = report.get("ip_info", {}).get("ip", "未知")
        country = report.get("ip_info", {}).get("country_name", "未知")
        score = report.get("score", 0)
        text = report.get("status_text", "")
        return f"节点体检助手 | {status_emoji} {text} ({score}分)\n出口: {ip} ({country})"

    def refresh(self, snapshot: Dict[str, Any]) -> None:
        if not self.icon:
            return
        cfg = load_config()
        report = snapshot.get("report") or {}
        status = report.get("status", "yellow")
        is_checking = bool(snapshot.get("is_checking"))
        self.icon.icon = _create_tray_icon(status, is_checking=is_checking, style=cfg.tray_style)
        self.icon.title = self._build_tooltip(snapshot)[:127]

    def run(self) -> None:
        cfg = load_config()
        menu = pystray.Menu(
            pystray.MenuItem("打开主窗口", self._open_dashboard, default=True),
            pystray.MenuItem("立即体检", self._check_now),
            pystray.MenuItem(
                lambda item: "恢复自动监控" if load_config().monitoring_paused else "暂停自动监控",
                self._toggle_pause,
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("退出", self._quit),
        )
        self.icon = pystray.Icon(
            name="node_health_monitor",
            icon=_create_tray_icon("yellow", is_checking=True, style=cfg.tray_style),
            title="节点体检助手 | 正在初始化...",
            menu=menu,
        )
        self.monitor.set_status_callback(self.refresh)
        self.icon.run()
