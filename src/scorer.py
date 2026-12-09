"""透明可解释的健康度评分引擎：计算节点健康分 (0-100)、绿黄红灯状态与扣分明细。"""

from __future__ import annotations

from typing import Any, Dict, List


def evaluate_health(probe_data: Dict[str, Any], is_known_dirty: bool = False) -> Dict[str, Any]:
    """
    综合评分规则（满分 100）：
    1. 目标服务真实可用性（权重 45 分）：任意已选服务红灯 -> 直接判红且健康分封顶 40。
    2. IP 纯净度与类型（权重 25 分）：根据滥用分扣分，原生住宅加分。
    3. Google 人机风控（权重 20 分）：触发验证码扣 20 分并判红/黄。
    4. 地区合规与延迟（权重 10 分）：延迟过高扣分。
    """
    ip_info = probe_data.get("ip_info", {})
    captcha = probe_data.get("google_captcha", {})
    services: List[Dict[str, Any]] = probe_data.get("services", [])

    breakdown: List[Dict[str, Any]] = []
    reasons: List[str] = []

    if not ip_info.get("ok"):
        return {
            "score": 0,
            "status": "red",
            "status_text": "网络不可达",
            "summary": "无法获取当前出口 IP，请检查梯子是否已开启或代理端口是否正确",
            "reasons": ["出口 IP 获取失败"],
            "breakdown": [
                {"item": "基础网络连通性", "impact": -100, "desc": "无法连接外网或代理超时"}
            ],
        }

    # 1. 目标服务真实可用性 (45分)
    service_score = 45
    red_services = [s for s in services if s.get("status") == "red"]
    yellow_services = [s for s in services if s.get("status") == "yellow"]

    if services:
        per_fail = 45 / len(services)
        service_score -= int(round(len(red_services) * per_fail))
        service_score -= int(round(len(yellow_services) * (per_fail * 0.4)))
    for s in red_services:
        reasons.append(f"{s['name']} {s['label']}")
    for s in yellow_services:
        reasons.append(f"{s['name']} {s['label']}")

    breakdown.append({
        "item": "AI 服务真实可用性",
        "score": max(0, service_score),
        "max": 45,
        "desc": (
            f"全部 {len(services)} 项服务正常"
            if not red_services and not yellow_services
            else f"{len(red_services)} 项不可用 / {len(yellow_services)} 项异常"
        ),
    })

    # 2. IP 纯净度与类型 (25分)
    abuse_score = int(ip_info.get("abuse_score", 0))
    purity_score = 25
    purity_deduct = int(round(abuse_score * 0.25))
    purity_score = max(0, purity_score - purity_deduct)
    if ip_info.get("is_abuser") or abuse_score >= 60:
        reasons.append(f"IP 滥用风险分过高 ({abuse_score}/100)")
    elif ip_info.get("is_datacenter"):
        reasons.append("机房 IDC IP（存在一定风控特征）")

    breakdown.append({
        "item": "IP 纯净度与类型",
        "score": purity_score,
        "max": 25,
        "desc": f"{ip_info.get('ip_type', '未知')} · 滥用分 {abuse_score}/100",
    })

    # 3. Google 人机风控 (20分)
    captcha_status = captcha.get("status", "green")
    captcha_score = 20 if captcha_status == "green" else (10 if captcha_status == "yellow" else 0)
    if captcha_status == "red":
        reasons.append(captcha.get("detail") or "触发 Google 验证码")
    breakdown.append({
        "item": "Google 人机风控",
        "score": captcha_score,
        "max": 20,
        "desc": captcha.get("label", "正常"),
    })

    # 4. 地区合规与延迟 (10分)
    latencies = [s["latency_ms"] for s in services if isinstance(s.get("latency_ms"), int)]
    avg_latency = int(sum(latencies) / len(latencies)) if latencies else 0
    perf_score = 10
    if avg_latency > 2200:
        perf_score = 3
        reasons.append(f"节点平均延迟过高 ({avg_latency}ms)")
    elif avg_latency > 1200:
        perf_score = 7
    breakdown.append({
        "item": "地区与响应延迟",
        "score": perf_score,
        "max": 10,
        "desc": f"{ip_info.get('country_name', '未知')} · 平均延迟 {avg_latency}ms" if avg_latency else ip_info.get("country_name", "未知"),
    })

    total = max(0, min(100, service_score + purity_score + captcha_score + perf_score))

    # 一票否决与灯色判定
    if red_services or captcha_status == "red" or ip_info.get("is_tor") or abuse_score >= 75:
        status = "red"
        total = min(total, 40)
        status_text = "已变脏 / 不可用"
        summary = "存在阻断性问题：" + "；".join(reasons[:3])
    elif is_known_dirty:
        status = "yellow" if not red_services else "red"
        total = min(total, 68)
        status_text = "历史脏 IP 预警"
        summary = "该 IP 曾被记录为脏 IP，建议观察或切换更干净的节点"
        reasons.insert(0, "命中本地脏 IP 避坑库")
    elif yellow_services or abuse_score >= 38 or total < 75:
        status = "yellow"
        status_text = "存在风控隐患"
        summary = "服务暂可用，但建议关注：" + ("；".join(reasons[:2]) if reasons else "机房特征或延迟偏高")
    else:
        status = "green"
        status_text = "干净可用"
        summary = "节点纯净度良好，已选 AI 服务全部畅通，可放心使用"

    return {
        "score": total,
        "status": status,
        "status_text": status_text,
        "summary": summary,
        "reasons": reasons,
        "breakdown": breakdown,
        "avg_latency_ms": avg_latency,
    }
