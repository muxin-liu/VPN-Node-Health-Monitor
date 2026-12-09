"""通用代理适配层：不绑定任何特定梯子客户端，支持自动系统代理 / 直连(TUN) / 手动 HTTP·SOCKS5。"""

from __future__ import annotations

import os
import sys
from typing import Optional, Tuple

from src.config import AppConfig


def read_windows_system_proxy() -> Optional[str]:
    """从 Windows 注册表读取当前系统代理地址（通用适配 Clash/v2rayN/Shadowsocks/IE 等）"""
    if sys.platform != "win32":
        return None
    try:
        import winreg

        key_path = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
            enabled, _ = winreg.QueryValueEx(key, "ProxyEnable")
            if not enabled:
                return None
            server, _ = winreg.QueryValueEx(key, "ProxyServer")
            if not server:
                return None
            server = str(server).strip()
            # 处理类似 "http=127.0.0.1:7890;https=127.0.0.1:7890" 的多协议格式
            if ";" in server:
                parts = dict(
                    item.split("=", 1) for item in server.split(";") if "=" in item
                )
                chosen = parts.get("https") or parts.get("http") or parts.get("socks")
                if not chosen:
                    return None
                server = chosen.strip()
            elif "=" in server:
                proto, addr = server.split("=", 1)
                if proto.lower().startswith("socks"):
                    return f"socks5://{addr.strip()}"
                server = addr.strip()

            if "://" not in server:
                server = f"http://{server}"
            return server
    except Exception:
        return None


def resolve_proxy(cfg: AppConfig) -> Tuple[Optional[str], bool, str]:
    """
    根据配置解析当前应使用的代理。

    返回: (proxy_url, trust_env, mode_description)
    """
    mode = cfg.proxy_mode
    if mode == "direct":
        return None, False, "直连 / TUN 全局路由模式"

    if mode == "manual":
        raw = (cfg.manual_proxy or "").strip()
        if not raw:
            return None, False, "手动代理未填写（回落直连）"
        if "://" not in raw:
            raw = f"http://{raw}"
        return raw, False, f"手动代理 ({raw})"

    # auto 模式：优先读取 Windows 系统代理 -> 环境变量 -> 直连(适配 TUN/软路由)
    win_proxy = read_windows_system_proxy()
    if win_proxy:
        return win_proxy, False, f"自动跟随系统代理 ({win_proxy})"

    env_proxy = (
        os.environ.get("HTTPS_PROXY")
        or os.environ.get("https_proxy")
        or os.environ.get("HTTP_PROXY")
        or os.environ.get("http_proxy")
    )
    if env_proxy:
        return env_proxy, True, f"环境变量代理 ({env_proxy})"

    return None, False, "自动模式（未检测到系统代理，走当前默认网卡 / TUN）"
