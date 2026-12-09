"""多维度网络探针引擎：GeoIP、IP 纯净度、Google 风控、Antigravity / Gemini / ChatGPT / Claude 真实可达性检测。"""

from __future__ import annotations

import asyncio
import time
from typing import Any, Dict, List, Optional

import httpx

from src.config import AppConfig
from src.proxy_utils import resolve_proxy

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}

# 常见 AI 服务普遍受限的地区代码
RESTRICTED_COUNTRIES = {"CN", "HK", "MO", "RU", "BY", "KP", "IR", "SY", "CU"}

# 国家代码到中文简名映射（常见节点地区）
COUNTRY_NAMES = {
    "US": "美国",
    "JP": "日本",
    "SG": "新加坡",
    "TW": "中国台湾",
    "KR": "韩国",
    "GB": "英国",
    "DE": "德国",
    "FR": "法国",
    "NL": "荷兰",
    "CA": "加拿大",
    "AU": "澳大利亚",
    "HK": "中国香港",
    "CN": "中国大陆",
    "RU": "俄罗斯",
    "IN": "印度",
    "MY": "马来西亚",
    "TH": "泰国",
    "VN": "越南",
    "PH": "菲律宾",
    "ID": "印度尼西亚",
}


def _country_label(code: str, fallback: str = "") -> str:
    code = (code or "").upper()
    if code in COUNTRY_NAMES:
        return COUNTRY_NAMES[code]
    return fallback or code or "未知"


async def _fetch_ip_intelligence(client: httpx.AsyncClient) -> Dict[str, Any]:
    """获取当前出口 IP、归属地、ASN 与风控纯净度（优先 ipapi.is，失败自动回落）"""
    # 主源：ipapi.is（免 Key，含机房/住宅/代理/滥用信息）
    try:
        resp = await client.get("https://api.ipapi.is/", timeout=8.0)
        if resp.status_code == 200:
            data = resp.json()
            ip = data.get("ip", "")
            if ip:
                loc = data.get("location") or {}
                asn = data.get("asn") or {}
                comp = data.get("company") or {}
                cc = (loc.get("country_code") or "").upper()

                is_dc = bool(data.get("is_datacenter"))
                is_proxy = bool(data.get("is_proxy"))
                is_vpn = bool(data.get("is_vpn"))
                is_tor = bool(data.get("is_tor"))
                is_abuser = bool(data.get("is_abuser"))
                is_bogon = bool(data.get("is_bogon"))

                # 解析 company.abuser_score / asn.abuser_score（格式常为 "0.0025 (Low)"）
                raw_score = (
                    comp.get("abuser_score")
                    or asn.get("abuser_score")
                    or "0"
                )
                abuse_score = _parse_abuse_score(
                    raw_score, is_abuser=is_abuser, is_tor=is_tor, is_dc=is_dc, is_proxy=is_proxy, is_vpn=is_vpn
                )

                ip_type = "原生住宅 / ISP"
                if is_tor:
                    ip_type = "Tor 匿名节点"
                elif is_dc:
                    ip_type = "数据中心机房 (IDC)"
                elif (comp.get("type") or "").lower() == "business":
                    ip_type = "商业宽带 / 广播"

                return {
                    "ok": True,
                    "source": "ipapi.is",
                    "ip": ip,
                    "country_code": cc,
                    "country_name": _country_label(cc, loc.get("country", "")),
                    "city": loc.get("city") or "",
                    "asn": f"AS{asn.get('asn', '')} {asn.get('org') or comp.get('name') or ''}".strip(),
                    "ip_type": ip_type,
                    "is_datacenter": is_dc,
                    "is_proxy": is_proxy,
                    "is_vpn": is_vpn,
                    "is_tor": is_tor,
                    "is_abuser": is_abuser,
                    "is_bogon": is_bogon,
                    "abuse_score": abuse_score,
                }
    except Exception:
        pass

    # 备源 1：ipwho.is
    try:
        resp = await client.get("https://ipwho.is/", timeout=8.0)
        if resp.status_code == 200:
            data = resp.json()
            if data.get("success") and data.get("ip"):
                cc = (data.get("country_code") or "").upper()
                conn = data.get("connection") or {}
                sec = data.get("security") or {}
                is_dc = bool(sec.get("hosting"))
                is_proxy = bool(sec.get("proxy"))
                is_vpn = bool(sec.get("vpn"))
                is_tor = bool(sec.get("tor"))
                abuse_score = _parse_abuse_score("0", is_abuser=False, is_tor=is_tor, is_dc=is_dc, is_proxy=is_proxy, is_vpn=is_vpn)
                return {
                    "ok": True,
                    "source": "ipwho.is",
                    "ip": data["ip"],
                    "country_code": cc,
                    "country_name": _country_label(cc, data.get("country", "")),
                    "city": data.get("city") or "",
                    "asn": f"AS{conn.get('asn', '')} {conn.get('org') or conn.get('isp') or ''}".strip(),
                    "ip_type": "数据中心机房 (IDC)" if is_dc else "常规宽带 / ISP",
                    "is_datacenter": is_dc,
                    "is_proxy": is_proxy,
                    "is_vpn": is_vpn,
                    "is_tor": is_tor,
                    "is_abuser": False,
                    "is_bogon": False,
                    "abuse_score": abuse_score,
                }
    except Exception:
        pass

    # 备源 2：ipinfo.io
    try:
        resp = await client.get("https://ipinfo.io/json", timeout=8.0)
        if resp.status_code == 200:
            data = resp.json()
            if data.get("ip"):
                cc = (data.get("country") or "").upper()
                return {
                    "ok": True,
                    "source": "ipinfo.io",
                    "ip": data["ip"],
                    "country_code": cc,
                    "country_name": _country_label(cc),
                    "city": data.get("city") or "",
                    "asn": data.get("org") or "未知",
                    "ip_type": "常规网络 (备源)",
                    "is_datacenter": False,
                    "is_proxy": False,
                    "is_vpn": False,
                    "is_tor": False,
                    "is_abuser": False,
                    "is_bogon": False,
                    "abuse_score": 15,
                }
    except Exception:
        pass

    return {
        "ok": False,
        "source": "none",
        "ip": "未知",
        "country_code": "",
        "country_name": "未知",
        "city": "",
        "asn": "获取失败",
        "ip_type": "未知",
        "is_datacenter": False,
        "is_proxy": False,
        "is_vpn": False,
        "is_tor": False,
        "is_abuser": False,
        "is_bogon": False,
        "abuse_score": 0,
    }


def _parse_abuse_score(
    raw: Any,
    *,
    is_abuser: bool,
    is_tor: bool,
    is_dc: bool,
    is_proxy: bool,
    is_vpn: bool,
) -> int:
    """将 ipapi.is 的小数/字符串滥用分与风险标志合成为 0-100 的滥用分（越低越干净）"""
    base = 0.0
    try:
        token = str(raw).split()[0]
        val = float(token)
        # ipapi.is 的 abuser_score 通常是 0.0 ~ 1.0 之间的小数
        if val <= 1.0:
            base = val * 100.0
        else:
            base = min(100.0, val)
    except Exception:
        base = 0.0

    # 结合风险特征加权，保证评分符合实际风控体感
    score = base
    if is_dc:
        score = max(score, 18) + 8
    if is_proxy or is_vpn:
        score += 12
    if is_abuser:
        score = max(score, 65) + 15
    if is_tor:
        score = max(score, 85)
    return max(0, min(100, int(round(score))))


async def _probe_google_captcha(client: httpx.AsyncClient) -> Dict[str, Any]:
    """检测 Google 搜索是否触发人机验证码 (/sorry/index)"""
    t0 = time.perf_counter()
    try:
        resp = await client.get(
            "https://www.google.com/generate_204",
            timeout=6.0,
            follow_redirects=False,
        )
        # 再探测一次轻量搜索页头，观察是否重定向到 /sorry
        resp2 = await client.get(
            "https://www.google.com/search?q=test&hl=en",
            timeout=6.0,
            follow_redirects=False,
        )
        latency = int((time.perf_counter() - t0) * 1000)
        loc = (resp2.headers.get("location") or "").lower()
        if resp2.status_code == 429 or "/sorry" in loc:
            return {
                "ok": False,
                "status": "red",
                "label": "触发人机验证",
                "detail": "Google 返回验证码拦截 (/sorry)",
                "latency_ms": latency,
            }
        if resp.status_code in (200, 204) and resp2.status_code in (200, 302):
            return {
                "ok": True,
                "status": "green",
                "label": "未触发验证",
                "detail": "正常放行",
                "latency_ms": latency,
            }
        return {
            "ok": True,
            "status": "yellow",
            "label": f"状态异常 ({resp2.status_code})",
            "detail": "响应状态非标准放行",
            "latency_ms": latency,
        }
    except Exception as exc:
        return {
            "ok": False,
            "status": "red",
            "label": "连接失败",
            "detail": f"无法访问 Google: {type(exc).__name__}",
            "latency_ms": None,
        }


async def _probe_gemini(
    client: httpx.AsyncClient, country_code: str, api_key: str = ""
) -> Dict[str, Any]:
    """探测 Gemini 网页端与 API 可用性"""
    if country_code in RESTRICTED_COUNTRIES:
        return {
            "id": "gemini",
            "name": "Gemini",
            "ok": False,
            "status": "red",
            "label": "地区不支持",
            "detail": f"当前出口地区 ({country_code}) 不支持 Gemini 服务",
            "latency_ms": None,
        }

    t0 = time.perf_counter()
    try:
        resp = await client.get(
            "https://gemini.google.com/",
            timeout=8.0,
            follow_redirects=True,
        )
        latency = int((time.perf_counter() - t0) * 1000)
        final_url = str(resp.url).lower()

        if resp.status_code == 403 or "unavailable" in final_url or "/sorry" in final_url:
            return {
                "id": "gemini",
                "name": "Gemini",
                "ok": False,
                "status": "red",
                "label": "访问被拒绝",
                "detail": f"HTTP {resp.status_code} 或被风控重定向",
                "latency_ms": latency,
            }

        # 如果用户提供了 Gemini API Key，做一次极轻量的模型列表探测
        if api_key.strip():
            api_resp = await client.get(
                f"https://generativelanguage.googleapis.com/v1beta/models?key={api_key.strip()}",
                timeout=8.0,
            )
            if api_resp.status_code == 200:
                return {
                    "id": "gemini",
                    "name": "Gemini",
                    "ok": True,
                    "status": "green",
                    "label": "网页与 API 正常",
                    "detail": "网页可达且 API Key 验证通过",
                    "latency_ms": latency,
                }
            if api_resp.status_code in (400, 403):
                return {
                    "id": "gemini",
                    "name": "Gemini",
                    "ok": False,
                    "status": "red",
                    "label": "API 受限/拒绝",
                    "detail": f"API 返回 HTTP {api_resp.status_code}",
                    "latency_ms": latency,
                }

        if resp.status_code < 400:
            return {
                "id": "gemini",
                "name": "Gemini",
                "ok": True,
                "status": "green" if latency < 1800 else "yellow",
                "label": "正常可达" if latency < 1800 else "延迟较高",
                "detail": f"HTTP {resp.status_code} · 地区允许",
                "latency_ms": latency,
            }

        return {
            "id": "gemini",
            "name": "Gemini",
            "ok": False,
            "status": "red",
            "label": f"异常 ({resp.status_code})",
            "detail": f"HTTP {resp.status_code}",
            "latency_ms": latency,
        }
    except Exception as exc:
        return {
            "id": "gemini",
            "name": "Gemini",
            "ok": False,
            "status": "red",
            "label": "连接超时/失败",
            "detail": f"探测失败: {type(exc).__name__}",
            "latency_ms": None,
        }


async def _probe_antigravity(client: httpx.AsyncClient, country_code: str) -> Dict[str, Any]:
    """探测 Antigravity 核心依赖端点（Google Auth / Cloud Code Assist）可达性"""
    if country_code in RESTRICTED_COUNTRIES:
        return {
            "id": "antigravity",
            "name": "Antigravity",
            "ok": False,
            "status": "red",
            "label": "地区不支持",
            "detail": f"当前出口地区 ({country_code}) 受限，请切换节点",
            "latency_ms": None,
        }

    t0 = time.perf_counter()
    try:
        # 探测 Google OAuth 与 Cloud Code Assist 端点 TLS + 连通性
        r1 = await client.get("https://oauth2.googleapis.com/tokeninfo", timeout=7.0)
        r2 = await client.get("https://cloudcode-pa.googleapis.com/", timeout=7.0)
        latency = int((time.perf_counter() - t0) * 1000 // 2)

        # 无凭据访问通常返回 400/401/404，说明链路直达服务端；403/451/429 则说明 IP 被拒
        if r1.status_code in (403, 429, 451) or r2.status_code in (403, 429, 451):
            return {
                "id": "antigravity",
                "name": "Antigravity",
                "ok": False,
                "status": "red",
                "label": "服务端拒绝",
                "detail": f"端点返回拒绝状态 ({r1.status_code}/{r2.status_code})",
                "latency_ms": latency,
            }

        return {
            "id": "antigravity",
            "name": "Antigravity",
            "ok": True,
            "status": "green" if latency < 1500 else "yellow",
            "label": "正常可达" if latency < 1500 else "延迟较高",
            "detail": "TLS 握手与服务端点均正常",
            "latency_ms": latency,
        }
    except Exception as exc:
        return {
            "id": "antigravity",
            "name": "Antigravity",
            "ok": False,
            "status": "red",
            "label": "连接失败",
            "detail": f"探测失败: {type(exc).__name__}",
            "latency_ms": None,
        }


async def _probe_chatgpt(client: httpx.AsyncClient, country_code: str) -> Dict[str, Any]:
    """探测 ChatGPT / OpenAI 网页与 API 连通性"""
    if country_code in RESTRICTED_COUNTRIES:
        return {
            "id": "chatgpt",
            "name": "ChatGPT / OpenAI",
            "ok": False,
            "status": "red",
            "label": "地区不支持",
            "detail": f"当前地区 ({country_code}) 不支持 OpenAI",
            "latency_ms": None,
        }

    t0 = time.perf_counter()
    try:
        # OpenAI API 端点无 Key 时返回 401 说明网络畅通；403/1020 说明 IP 被 Cloudflare 或地区拦截
        resp = await client.get("https://api.openai.com/v1/models", timeout=8.0)
        latency = int((time.perf_counter() - t0) * 1000)
        body = resp.text[:400].lower()

        if resp.status_code == 403 or "unsupported_country" in body or "cf-chl" in body:
            return {
                "id": "chatgpt",
                "name": "ChatGPT / OpenAI",
                "ok": False,
                "status": "red",
                "label": "IP 被拦截/地区受限",
                "detail": "OpenAI 返回 403 或地区不支持",
                "latency_ms": latency,
            }

        if resp.status_code in (200, 401):
            return {
                "id": "chatgpt",
                "name": "ChatGPT / OpenAI",
                "ok": True,
                "status": "green" if latency < 1800 else "yellow",
                "label": "正常可达" if latency < 1800 else "延迟较高",
                "detail": "API 与主站节点放行",
                "latency_ms": latency,
            }

        return {
            "id": "chatgpt",
            "name": "ChatGPT / OpenAI",
            "ok": False,
            "status": "yellow",
            "label": f"状态异常 ({resp.status_code})",
            "detail": f"HTTP {resp.status_code}",
            "latency_ms": latency,
        }
    except Exception as exc:
        return {
            "id": "chatgpt",
            "name": "ChatGPT / OpenAI",
            "ok": False,
            "status": "red",
            "label": "连接失败",
            "detail": f"探测失败: {type(exc).__name__}",
            "latency_ms": None,
        }


async def _probe_claude(client: httpx.AsyncClient, country_code: str) -> Dict[str, Any]:
    """探测 Claude / Claude Code (Anthropic API & Web) 连通性"""
    if country_code in RESTRICTED_COUNTRIES:
        return {
            "id": "claude",
            "name": "Claude / Claude Code",
            "ok": False,
            "status": "red",
            "label": "地区不支持",
            "detail": f"当前地区 ({country_code}) 不支持 Anthropic",
            "latency_ms": None,
        }

    t0 = time.perf_counter()
    try:
        # Anthropic API 无认证头访问返回 401 说明网络直达且未被风控拦截；403 则为地区/IP 封锁
        resp = await client.post(
            "https://api.anthropic.com/v1/messages",
            json={},
            timeout=8.0,
        )
        latency = int((time.perf_counter() - t0) * 1000)
        body = resp.text[:400].lower()

        if resp.status_code == 403 or "permission" in body and "region" in body:
            return {
                "id": "claude",
                "name": "Claude / Claude Code",
                "ok": False,
                "status": "red",
                "label": "IP 被封锁/地区受限",
                "detail": "Anthropic 返回 403 拒绝访问",
                "latency_ms": latency,
            }

        if resp.status_code in (200, 400, 401):
            return {
                "id": "claude",
                "name": "Claude / Claude Code",
                "ok": True,
                "status": "green" if latency < 1800 else "yellow",
                "label": "正常可达" if latency < 1800 else "延迟较高",
                "detail": "Claude Code API 端点放行",
                "latency_ms": latency,
            }

        return {
            "id": "claude",
            "name": "Claude / Claude Code",
            "ok": False,
            "status": "yellow",
            "label": f"状态异常 ({resp.status_code})",
            "detail": f"HTTP {resp.status_code}",
            "latency_ms": latency,
        }
    except Exception as exc:
        return {
            "id": "claude",
            "name": "Claude / Claude Code",
            "ok": False,
            "status": "red",
            "label": "连接失败",
            "detail": f"探测失败: {type(exc).__name__}",
            "latency_ms": None,
        }


async def run_all_probes(cfg: AppConfig) -> Dict[str, Any]:
    """按配置并行执行所有已勾选的探针"""
    proxy_url, trust_env, proxy_desc = resolve_proxy(cfg)
    t_start = time.perf_counter()

    async with httpx.AsyncClient(
        proxy=proxy_url,
        trust_env=trust_env,
        headers=HEADERS,
        verify=True,
    ) as client:
        ip_info = await _fetch_ip_intelligence(client)
        cc = ip_info.get("country_code", "")

        selected = set(cfg.selected_services or [])
        tasks: List[Any] = [_probe_google_captcha(client)]
        task_keys = ["google_captcha"]

        if "antigravity" in selected:
            tasks.append(_probe_antigravity(client, cc))
            task_keys.append("antigravity")
        if "gemini" in selected:
            tasks.append(_probe_gemini(client, cc, cfg.gemini_api_key))
            task_keys.append("gemini")
        if "chatgpt" in selected:
            tasks.append(_probe_chatgpt(client, cc))
            task_keys.append("chatgpt")
        if "claude" in selected:
            tasks.append(_probe_claude(client, cc))
            task_keys.append("claude")

        probe_results = await asyncio.gather(*tasks, return_exceptions=True)

    duration_ms = int((time.perf_counter() - t_start) * 1000)
    mapped: Dict[str, Any] = {}
    services: List[Dict[str, Any]] = []

    for key, res in zip(task_keys, probe_results):
        if isinstance(res, Exception):
            res = {
                "id": key,
                "name": key,
                "ok": False,
                "status": "red",
                "label": "探测异常",
                "detail": str(res),
                "latency_ms": None,
            }
        if key == "google_captcha":
            mapped["google_captcha"] = res
        else:
            services.append(res)

    return {
        "proxy_desc": proxy_desc,
        "duration_ms": duration_ms,
        "ip_info": ip_info,
        "google_captcha": mapped.get("google_captcha", {}),
        "services": services,
    }
