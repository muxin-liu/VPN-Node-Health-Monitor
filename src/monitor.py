"""后台巡检调度器与状态机（防抖 + 冷却 + 脏 IP 避坑触发）。"""

from __future__ import annotations

import asyncio
import threading
import time
from datetime import datetime
from typing import Any, Callable, Dict, Optional

from src.config import load_config, update_config
from src.detector import scan_installed_software
from src.notifier import send_toast_alert
from src.probes import run_all_probes
from src.scorer import evaluate_health
from src.storage import append_history, get_dirty_ips, mark_dirty_ip


class HealthMonitor:
    """节点健康后台监控调度器"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._wake_event = threading.Event()
        self._on_status_change: Optional[Callable[[Dict[str, Any]], None]] = None

        self.is_checking: bool = False
        self.latest_report: Optional[Dict[str, Any]] = None
        self.next_check_ts: float = 0.0

        self._consecutive_failures: int = 0
        self._last_ip: Optional[str] = None
        self._last_status: Optional[str] = None
        self._last_alert_ts_by_ip: Dict[str, float] = {}
        self._installed_cache = scan_installed_software()

    def set_status_callback(self, cb: Callable[[Dict[str, Any]], None]) -> None:
        self._on_status_change = cb

    def get_installed_software(self, refresh: bool = False):
        if refresh:
            self._installed_cache = scan_installed_software()
        return self._installed_cache

    def init_first_run_selection(self) -> None:
        """首次启动时，若扫描到本机已安装软件，则自动将其设为默认勾选"""
        cfg = load_config()
        if cfg.first_scan_done:
            return
        scanned = self.get_installed_software(refresh=True)
        installed_ids = [item["id"] for item in scanned if item.get("installed")]
        # 如果本机检测到至少一款，优先勾选检测到的 + gemini 网页；否则保留默认全选
        if installed_ids:
            if "gemini" not in installed_ids:
                installed_ids.append("gemini")
            update_config({"selected_services": installed_ids, "first_scan_done": True})
        else:
            update_config({"first_scan_done": True})

    def trigger_now(self) -> None:
        """唤醒后台线程立即执行一次体检"""
        self._wake_event.set()

    def start(self) -> None:
        self.init_first_run_selection()
        t = threading.Thread(target=self._loop, name="HealthMonitorLoop", daemon=True)
        t.start()

    def stop(self) -> None:
        self._stop_event.set()
        self._wake_event.set()

    def _loop(self) -> None:
        # 启动后立即执行首次体检
        self.run_once_sync()
        while not self._stop_event.is_set():
            cfg = load_config()
            interval_sec = max(60, cfg.check_interval_minutes * 60)
            self.next_check_ts = time.time() + interval_sec
            triggered = self._wake_event.wait(timeout=interval_sec)
            self._wake_event.clear()
            if self._stop_event.is_set():
                break
            cfg = load_config()
            if cfg.monitoring_paused and not triggered:
                continue
            self.run_once_sync()

    def run_once_sync(self) -> Dict[str, Any]:
        """同步包装执行一次完整体检"""
        with self._lock:
            self.is_checking = True
            self._notify_tray()
            try:
                cfg = load_config()
                probe_data = asyncio.run(run_all_probes(cfg))
                ip_info = probe_data.get("ip_info", {})
                ip = ip_info.get("ip", "未知")
                dirty_map = get_dirty_ips()
                is_known_dirty = ip in dirty_map

                eval_res = evaluate_health(probe_data, is_known_dirty=is_known_dirty)
                now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                short_time = datetime.now().strftime("%m-%d %H:%M")

                ip_changed = bool(self._last_ip and ip != "未知" and ip != self._last_ip)
                raw_status = eval_res["status"]

                # 防抖处理：如果上次是绿灯，本次突然变红且未命中地区硬封锁/已知脏IP，先按防抖计数观察
                effective_status = raw_status
                if raw_status == "red":
                    self._consecutive_failures += 1
                    hard_block = is_known_dirty or any(
                        "地区" in r or "验证码" in r for r in eval_res.get("reasons", [])
                    )
                    if (
                        not hard_block
                        and self._last_status == "green"
                        and self._consecutive_failures < cfg.debounce_failures
                    ):
                        effective_status = "yellow"
                        eval_res["status"] = "yellow"
                        eval_res["status_text"] = "波动观察中"
                        eval_res["summary"] = (
                            f"第 {self._consecutive_failures}/{cfg.debounce_failures} 次异常，防抖观察中"
                        )
                else:
                    self._consecutive_failures = 0

                # 如果确认变红，写入已知脏 IP 避坑库
                if effective_status == "red" and ip != "未知":
                    mark_dirty_ip(
                        ip=ip,
                        country=ip_info.get("country_name", "未知"),
                        reason="；".join(eval_res.get("reasons", [])[:2]) or "节点探测不可用",
                    )

                report = {
                    "checked_at": now_str,
                    "short_time": short_time,
                    "ip_changed": ip_changed,
                    "previous_ip": self._last_ip,
                    "is_known_dirty": is_known_dirty,
                    **probe_data,
                    **eval_res,
                }
                self.latest_report = report

                # 写入历史记录（仅当 IP 变化、首次记录或状态非绿时重点记录，也可全部记录）
                append_history({
                    "time": short_time,
                    "checked_at": now_str,
                    "ip": ip,
                    "country_code": ip_info.get("country_code", ""),
                    "country_name": ip_info.get("country_name", "未知"),
                    "ip_type": ip_info.get("ip_type", "未知"),
                    "score": eval_res["score"],
                    "abuse_score": ip_info.get("abuse_score", 0),
                    "status": effective_status,
                    "status_text": eval_res["status_text"],
                    "reason": "；".join(eval_res.get("reasons", [])[:2]) or "全项通过",
                    "ip_changed": ip_changed,
                })

                self._maybe_alert(cfg, report, ip, effective_status, is_known_dirty)

                if ip != "未知":
                    self._last_ip = ip
                self._last_status = effective_status
                return report
            finally:
                self.is_checking = False
                self._notify_tray()

    def _maybe_alert(
        self,
        cfg,
        report: Dict[str, Any],
        ip: str,
        status: str,
        is_known_dirty: bool,
    ) -> None:
        """判断是否满足主动弹窗条件（防骚扰冷却）"""
        should_alert = False
        title = ""
        if status == "red" and cfg.alert_on_red:
            should_alert = True
            title = "🔴 节点 IP 已变脏或不可用，请切换节点"
        elif is_known_dirty and cfg.alert_on_known_dirty and status != "green":
            should_alert = True
            title = "⚠️ 检测到切换回已知脏 IP，建议立即更换"
        elif status == "yellow" and cfg.alert_on_yellow and self._last_status == "green":
            should_alert = True
            title = "🟡 节点存在风控隐患，请注意"

        if not should_alert:
            return

        now = time.time()
        last_ts = self._last_alert_ts_by_ip.get(ip, 0.0)
        if now - last_ts < cfg.cooldown_minutes * 60:
            return

        self._last_alert_ts_by_ip[ip] = now
        country = report.get("ip_info", {}).get("country_name", "未知")
        reasons = "；".join(report.get("reasons", [])[:2]) or report.get("summary", "")
        msg = f"出口 {ip} ({country}) · {reasons}"
        send_toast_alert(title, msg, f"http://127.0.0.1:{cfg.port}")

    def _notify_tray(self) -> None:
        if self._on_status_change:
            try:
                self._on_status_change(self.get_snapshot())
            except Exception:
                pass

    def get_snapshot(self) -> Dict[str, Any]:
        cfg = load_config()
        return {
            "is_checking": self.is_checking,
            "next_check_ts": self.next_check_ts,
            "monitoring_paused": cfg.monitoring_paused,
            "report": self.latest_report,
        }


monitor = HealthMonitor()
