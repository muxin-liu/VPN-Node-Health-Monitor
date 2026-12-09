"""配置管理模块：持久化用户代理模式、主题偏好、检测项勾选与提醒策略。"""

from __future__ import annotations

import json
import os
import sys
import threading
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import List

BASE_DIR = Path(__file__).resolve().parent.parent
if getattr(sys, "frozen", False):
    DATA_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "NodeHealthMonitor" / "data"
else:
    DATA_DIR = BASE_DIR / "data"
CONFIG_FILE = DATA_DIR / "config.json"

ALL_SERVICES = ("antigravity", "gemini", "chatgpt", "claude")


@dataclass
class AppConfig:
    """应用全局配置"""

    # 代理设置：auto(自动跟随系统代理/TUN) | direct(直连/TUN) | manual(手动HTTP/SOCKS5)
    proxy_mode: str = "auto"
    manual_proxy: str = ""

    # 界面主题：system(跟随系统) | light(浅色) | dark(深色)
    theme: str = "system"

    # 巡检与提醒策略
    check_interval_minutes: int = 5
    debounce_failures: int = 2
    cooldown_minutes: int = 30
    alert_on_red: bool = True
    alert_on_yellow: bool = False
    alert_on_known_dirty: bool = True
    monitoring_paused: bool = False

    # 勾选需要检测的服务列表
    selected_services: List[str] = field(
        default_factory=lambda: ["antigravity", "gemini", "chatgpt", "claude"]
    )

    # 可选增强配置
    gemini_api_key: str = ""
    tray_style: str = "traffic_light"  # traffic_light | single_dot
    minimize_to_tray: bool = True
    auto_start: bool = False
    port: int = 18920
    first_scan_done: bool = False


_config_lock = threading.Lock()


def load_config() -> AppConfig:
    """读取本地配置，不存在时创建默认配置"""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with _config_lock:
        if not CONFIG_FILE.exists():
            cfg = AppConfig()
            CONFIG_FILE.write_text(
                json.dumps(asdict(cfg), ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            return cfg
        try:
            raw = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            defaults = asdict(AppConfig())
            defaults.update({k: v for k, v in raw.items() if k in defaults})
            # 过滤未知服务名
            defaults["selected_services"] = [
                s for s in defaults.get("selected_services", []) if s in ALL_SERVICES
            ]
            return AppConfig(**defaults)
        except Exception:
            return AppConfig()


def save_config(cfg: AppConfig) -> AppConfig:
    """保存配置到磁盘"""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with _config_lock:
        CONFIG_FILE.write_text(
            json.dumps(asdict(cfg), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    return cfg


def update_config(patch: dict) -> AppConfig:
    """局部更新配置并保存"""
    cfg = load_config()
    data = asdict(cfg)
    for k, v in patch.items():
        if k in data:
            if k == "selected_services" and isinstance(v, list):
                data[k] = [s for s in v if s in ALL_SERVICES]
            elif k == "proxy_mode" and v in ("auto", "direct", "manual"):
                data[k] = v
            elif k == "theme" and v in ("system", "light", "dark"):
                data[k] = v
            elif k == "check_interval_minutes":
                data[k] = max(1, min(120, int(v)))
            elif k == "debounce_failures":
                data[k] = max(1, min(5, int(v)))
            elif k == "cooldown_minutes":
                data[k] = max(1, min(240, int(v)))
            else:
                data[k] = v
    cfg = save_config(AppConfig(**data))
    if "auto_start" in patch:
        apply_auto_start(bool(cfg.auto_start))
    return cfg


def apply_auto_start(enabled: bool) -> None:
    """设置或取消 Windows 开机自启动（HKCU Run）"""
    if sys.platform != "win32":
        return
    try:
        import winreg

        key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
        app_name = "NodeHealthMonitor"
        if getattr(sys, "frozen", False):
            cmd = f'"{sys.executable}" --minimized'
        else:
            venv_pyw = BASE_DIR / ".venv" / "Scripts" / "pythonw.exe"
            py_exec = str(venv_pyw) if venv_pyw.exists() else sys.executable
            cmd = f'"{py_exec}" "{BASE_DIR / "main.py"}" --minimized'
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                winreg.SetValueEx(key, app_name, 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(key, app_name)
                except FileNotFoundError:
                    pass
    except Exception:
        pass
