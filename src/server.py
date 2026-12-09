"""FastAPI 本地控制面板后端 API。"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Dict

from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse

from src.config import load_config, update_config
from src.monitor import monitor
from src.storage import (
    clear_history,
    get_dirty_ips,
    get_history,
    remove_dirty_ip,
    update_ip_note,
)

if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
    WEB_DIR = Path(sys._MEIPASS) / "src" / "web"
else:
    WEB_DIR = Path(__file__).resolve().parent / "web"

app = FastAPI(title="节点体检助手", version="1.0.0")


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    html_file = WEB_DIR / "index.html"
    return HTMLResponse(content=html_file.read_text(encoding="utf-8"))


@app.get("/api/status")
def api_status() -> Dict[str, Any]:
    cfg = load_config()
    snap = monitor.get_snapshot()
    return {
        "snapshot": snap,
        "config": {
            "proxy_mode": cfg.proxy_mode,
            "manual_proxy": cfg.manual_proxy,
            "theme": cfg.theme,
            "check_interval_minutes": cfg.check_interval_minutes,
            "debounce_failures": cfg.debounce_failures,
            "cooldown_minutes": cfg.cooldown_minutes,
            "alert_on_red": cfg.alert_on_red,
            "alert_on_yellow": cfg.alert_on_yellow,
            "alert_on_known_dirty": cfg.alert_on_known_dirty,
            "monitoring_paused": cfg.monitoring_paused,
            "selected_services": cfg.selected_services,
            "gemini_api_key": cfg.gemini_api_key,
            "tray_style": cfg.tray_style,
            "minimize_to_tray": cfg.minimize_to_tray,
            "auto_start": cfg.auto_start,
        },
        "installed_software": monitor.get_installed_software(refresh=False),
    }


@app.post("/api/check")
def api_check_now() -> Dict[str, Any]:
    """立即执行一次体检（同步返回最新结果）"""
    if monitor.is_checking:
        return {"ok": True, "checking": True, "snapshot": monitor.get_snapshot()}
    report = monitor.run_once_sync()
    return {"ok": True, "checking": False, "report": report, "snapshot": monitor.get_snapshot()}


@app.post("/api/scan-software")
def api_scan_software() -> Dict[str, Any]:
    """重新扫描本机已安装的 AI 软件"""
    scanned = monitor.get_installed_software(refresh=True)
    return {"ok": True, "installed_software": scanned}


@app.post("/api/config")
def api_update_config(payload: Dict[str, Any]) -> Dict[str, Any]:
    """更新用户配置"""
    cfg = update_config(payload)
    # 若更新了托盘样式或暂停状态，立即刷新托盘
    monitor._notify_tray()
    return {"ok": True, "config": cfg.__dict__}


@app.get("/api/history")
def api_history(
    limit: int = Query(100, ge=1, le=200),
    status: str = Query("all"),
) -> Dict[str, Any]:
    return {
        "history": get_history(limit=limit, status_filter=status),
        "dirty_ips": list(get_dirty_ips().values()),
    }


@app.delete("/api/history")
def api_clear_history() -> Dict[str, Any]:
    clear_history()
    return {"ok": True}


@app.delete("/api/dirty/{ip}")
def api_remove_dirty(ip: str) -> Dict[str, Any]:
    removed = remove_dirty_ip(ip)
    return {"ok": removed}


@app.post("/api/dirty/{ip}/note")
def api_note_dirty(ip: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    ok = update_ip_note(ip, str(payload.get("note", "")))
    return {"ok": ok}
