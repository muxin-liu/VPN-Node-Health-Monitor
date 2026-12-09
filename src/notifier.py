"""Windows 原生桌面弹窗提醒模块。"""

from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


def send_toast_alert(title: str, message: str, dashboard_url: str) -> None:
    """发送 Windows 10/11 Toast 通知，点击可直接打开控制面板"""
    try:
        from winotify import Notification, audio

        toast = Notification(
            app_id="节点体检助手",
            title=title,
            msg=message,
            duration="long",
        )
        toast.set_audio(audio.Default, loop=False)
        toast.add_actions(label="打开控制面板", launch=dashboard_url)
        toast.show()
    except Exception as exc:
        logger.warning("发送 Windows 通知失败: %s", exc)
