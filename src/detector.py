"""本机已安装 AI 软件自动识别模块（支持 Antigravity、Claude Code、ChatGPT/Codex、Gemini）。"""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any, Dict, List


def _first_existing(paths: List[Path]) -> str | None:
    for p in paths:
        try:
            if p.exists():
                return str(p)
        except Exception:
            continue
    return None


def scan_installed_software() -> List[Dict[str, Any]]:
    """扫描本机已安装的 AI 软件与命令行工具"""
    home = Path.home()
    local_app = Path(os.environ.get("LOCALAPPDATA", home / "AppData" / "Local"))
    roaming_app = Path(os.environ.get("APPDATA", home / "AppData" / "Roaming"))
    program_files = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))

    results: List[Dict[str, Any]] = []

    # 1. Antigravity
    ag_evidence = _first_existing([
        local_app / "Programs" / "Antigravity" / "Antigravity.exe",
        local_app / "Antigravity",
        roaming_app / "Antigravity",
        home / ".gemini" / "antigravity",
        program_files / "Antigravity",
    ]) or shutil.which("agy")
    results.append({
        "id": "antigravity",
        "name": "Antigravity",
        "category": "AI IDE / 助手",
        "installed": bool(ag_evidence),
        "evidence": ag_evidence or "未检测到本地客户端（可手动勾选用于网络检测）",
    })

    # 2. Claude Code / Claude
    claude_cmd = shutil.which("claude")
    claude_dir = _first_existing([
        home / ".claude",
        roaming_app / "Claude",
        local_app / "AnthropicClaude",
        local_app / "Programs" / "Claude",
    ])
    claude_evidence = claude_cmd or claude_dir
    results.append({
        "id": "claude",
        "name": "Claude / Claude Code",
        "category": "CLI / 网页端",
        "installed": bool(claude_evidence),
        "evidence": claude_evidence or "未检测到 claude 命令或桌面端（网页端用户可手动勾选）",
    })

    # 3. ChatGPT / Codex
    codex_cmd = shutil.which("codex")
    gpt_dir = _first_existing([
        home / ".codex",
        local_app / "Programs" / "ChatGPT",
        roaming_app / "ChatGPT",
    ])
    # 检查 Windows Store 版 ChatGPT
    if not gpt_dir:
        win_apps = local_app / "Packages"
        if win_apps.exists():
            try:
                for item in win_apps.iterdir():
                    if item.name.startswith("OpenAI.ChatGPT"):
                        gpt_dir = str(item)
                        break
            except Exception:
                pass
    gpt_evidence = codex_cmd or gpt_dir
    results.append({
        "id": "chatgpt",
        "name": "ChatGPT / OpenAI",
        "category": "桌面端 / Codex / 网页端",
        "installed": bool(gpt_evidence),
        "evidence": gpt_evidence or "未检测到本地客户端（网页/API 用户可手动勾选）",
    })

    # 4. Gemini (网页端 & Gemini CLI)
    gemini_cmd = shutil.which("gemini")
    gemini_dir = _first_existing([
        home / ".gemini" / "GEMINI.md",
        home / ".gemini",
    ])
    gemini_evidence = gemini_cmd or gemini_dir
    results.append({
        "id": "gemini",
        "name": "Gemini",
        "category": "网页端 / API / CLI",
        "installed": bool(gemini_evidence),
        "evidence": gemini_evidence or "网页/API 常用服务（推荐勾选）",
    })

    return results
