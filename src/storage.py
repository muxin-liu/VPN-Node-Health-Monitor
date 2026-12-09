"""历史记录与已知脏 IP 避坑库持久化模块。"""

from __future__ import annotations

import json
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.config import DATA_DIR

HISTORY_FILE = DATA_DIR / "history.json"
DIRTY_IPS_FILE = DATA_DIR / "dirty_ips.json"
MAX_HISTORY_ITEMS = 200

_storage_lock = threading.Lock()


def _read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _write_json(path: Path, data: Any) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def append_history(record: Dict[str, Any]) -> None:
    """追加一条体检历史记录"""
    with _storage_lock:
        items: List[Dict[str, Any]] = _read_json(HISTORY_FILE, [])
        items.insert(0, record)
        if len(items) > MAX_HISTORY_ITEMS:
            items = items[:MAX_HISTORY_ITEMS]
        _write_json(HISTORY_FILE, items)


def get_history(limit: int = 100, status_filter: Optional[str] = None) -> List[Dict[str, Any]]:
    """查询体检历史记录"""
    with _storage_lock:
        items: List[Dict[str, Any]] = _read_json(HISTORY_FILE, [])
    if status_filter and status_filter != "all":
        items = [item for item in items if item.get("status") == status_filter]
    return items[:limit]


def clear_history() -> None:
    """清空历史记录"""
    with _storage_lock:
        _write_json(HISTORY_FILE, [])


def get_dirty_ips() -> Dict[str, Dict[str, Any]]:
    """获取已知脏 IP 避坑库"""
    with _storage_lock:
        return _read_json(DIRTY_IPS_FILE, {})


def mark_dirty_ip(ip: str, country: str, reason: str, note: str = "") -> None:
    """将指定 IP 记入已知脏 IP 避坑库"""
    if not ip or ip == "未知":
        return
    with _storage_lock:
        dirty = _read_json(DIRTY_IPS_FILE, {})
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        existing = dirty.get(ip, {})
        dirty[ip] = {
            "ip": ip,
            "country": country or existing.get("country", "未知"),
            "reason": reason,
            "note": existing.get("note", note) or note,
            "first_seen": existing.get("first_seen", now),
            "last_seen": now,
            "hit_count": int(existing.get("hit_count", 0)) + 1,
        }
        _write_json(DIRTY_IPS_FILE, dirty)


def remove_dirty_ip(ip: str) -> bool:
    """从脏 IP 避坑库移除指定 IP（例如节点清洗恢复后）"""
    with _storage_lock:
        dirty = _read_json(DIRTY_IPS_FILE, {})
        if ip in dirty:
            del dirty[ip]
            _write_json(DIRTY_IPS_FILE, dirty)
            return True
    return False


def update_ip_note(ip: str, note: str) -> bool:
    """为脏 IP 添加或修改用户备注"""
    with _storage_lock:
        dirty = _read_json(DIRTY_IPS_FILE, {})
        if ip in dirty:
            dirty[ip]["note"] = note
            _write_json(DIRTY_IPS_FILE, dirty)
            return True
    return False
