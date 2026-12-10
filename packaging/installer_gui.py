"""Windows 11 Fluent 云母极简风（方案 A）现代安装向导：WebView2 渲染 + 自动覆盖旧版 + 保留用户数据。"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
import zipfile
from pathlib import Path

import webview

# 在 --windowed 模式下防止 stdout/stderr 为 None
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")


def _resource_path(rel: str) -> Path:
    if hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / rel
    return Path(__file__).resolve().parent / rel


def _create_shortcut(target_exe: Path, shortcut_path: Path, work_dir: Path) -> None:
    shortcut_path.parent.mkdir(parents=True, exist_ok=True)
    ps = (
        f'$ws = New-Object -ComObject WScript.Shell; '
        f'$s = $ws.CreateShortcut("{shortcut_path}"); '
        f'$s.TargetPath = "{target_exe}"; '
        f'$s.WorkingDirectory = "{work_dir}"; '
        f'$s.IconLocation = "{target_exe},0"; '
        f'$s.Description = "节点体检助手 (VPN Node Health Monitor)"; '
        f'$s.Save()'
    )
    subprocess.run(
        ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps],
        check=False,
        creationflags=0x08000000,
    )


def _stop_running_app() -> None:
    """覆盖安装前自动关闭正在运行的旧版进程，防止文件被占用"""
    if sys.platform != "win32":
        return
    for exe_name in ("节点体检助手.exe", "NodeHealthMonitor.exe"):
        try:
            subprocess.run(
                ["taskkill", "/IM", exe_name, "/F"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=0x08000000,
                check=False,
            )
        except Exception:
            pass
    time.sleep(0.4)


INSTALLER_HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <title>节点体检助手 · 安装向导</title>
  <style>
    :root {
      --bg: #f3f3f3;
      --card: #ffffff;
      --subtle: #f9f9f9;
      --border: #e5e5e5;
      --border-strong: #d4d4d4;
      --text: #1a1a1a;
      --text-sec: #5c5c5c;
      --text-muted: #8a8a8a;
      --accent: #0067c0;
      --accent-hover: #0058a6;
      --accent-text: #ffffff;
      --green: #0f7b0f;
      --red: #c42b1c;
    }
    @media (prefers-color-scheme: dark) {
      :root {
        --bg: #202020;
        --card: #2c2c2c;
        --subtle: #262626;
        --border: #3a3a3a;
        --border-strong: #4a4a4a;
        --text: #f5f5f5;
        --text-sec: #c2c2c2;
        --text-muted: #8e8e8e;
        --accent: #60cdff;
        --accent-hover: #79d5ff;
        --accent-text: #000000;
        --green: #6ccb5f;
        --red: #ff99a4;
      }
    }
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      font-family: "Segoe UI Variable", "Segoe UI", "Microsoft YaHei UI", sans-serif;
      background: var(--bg);
      color: var(--text);
      height: 100vh;
      padding: 20px 24px;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      user-select: none;
    }
    .hero {
      display: flex;
      align-items: center;
      gap: 16px;
      padding-bottom: 16px;
      border-bottom: 1px solid var(--border);
    }
    .app-icon {
      width: 54px;
      height: 54px;
      border-radius: 14px;
      background: #1c1f26;
      border: 1.5px solid #4a505e;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      gap: 4px;
      flex-shrink: 0;
      box-shadow: 0 4px 12px rgba(0, 0, 0, 0.22);
    }
    .dot { width: 9px; height: 9px; border-radius: 50%; }
    .dot.r { background: #ef4444; box-shadow: 0 0 6px #ef4444; }
    .dot.y { background: #facc15; box-shadow: 0 0 6px #facc15; }
    .dot.g { background: #22c55e; box-shadow: 0 0 6px #22c55e; }

    .title-row { display: flex; align-items: center; gap: 10px; }
    .title { font-size: 19px; font-weight: 600; }
    .ver {
      font-size: 11px;
      font-weight: 600;
      padding: 2px 8px;
      border-radius: 999px;
      background: var(--card);
      border: 1px solid var(--border-strong);
      color: var(--text-sec);
    }
    .subtitle { font-size: 12.5px; color: var(--text-sec); margin-top: 4px; }

    .card {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 16px 18px;
      margin: 14px 0;
    }
    .label { font-size: 13px; font-weight: 600; margin-bottom: 8px; display: block; }
    .path-row { display: flex; gap: 8px; margin-bottom: 14px; }
    .input {
      flex: 1;
      padding: 8px 11px;
      border-radius: 6px;
      border: 1px solid var(--border-strong);
      background: var(--subtle);
      color: var(--text);
      font-size: 12.5px;
      font-family: "Cascadia Code", "Consolas", "Microsoft YaHei UI", monospace;
    }
    .btn-sec {
      padding: 8px 14px;
      border-radius: 6px;
      border: 1px solid var(--border-strong);
      background: var(--card);
      color: var(--text);
      font-size: 13px;
      cursor: pointer;
    }
    .btn-sec:hover { background: var(--subtle); }

    .checks { display: flex; flex-direction: column; gap: 9px; font-size: 13px; color: var(--text); }
    .checks label { display: flex; align-items: center; gap: 8px; cursor: pointer; }
    .tip { font-size: 11.5px; color: var(--text-muted); margin-top: 10px; }

    .footer {
      display: flex;
      flex-direction: column;
      gap: 10px;
    }
    .track {
      height: 6px;
      border-radius: 999px;
      background: var(--border);
      overflow: hidden;
    }
    .fill {
      height: 100%;
      width: 0%;
      border-radius: 999px;
      background: var(--accent);
      transition: width 0.2s ease;
    }
    .action-row {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
    }
    .status { font-size: 12.5px; color: var(--text-sec); }
    .status.ok { color: var(--green); font-weight: 600; }
    .status.err { color: var(--red); }

    .btn-pri {
      background: var(--accent);
      color: var(--accent-text);
      border: none;
      padding: 9px 22px;
      border-radius: 6px;
      font-size: 13.5px;
      font-weight: 600;
      cursor: pointer;
    }
    .btn-pri:hover { background: var(--accent-hover); }
    .btn-pri:disabled { opacity: 0.55; cursor: not-allowed; }
  </style>
</head>
<body>
  <div class="hero">
    <div class="app-icon">
      <span class="dot r"></span>
      <span class="dot y"></span>
      <span class="dot g"></span>
    </div>
    <div>
      <div class="title-row">
        <span class="title">节点体检助手</span>
        <span class="ver">v1.0.0</span>
      </div>
      <div class="subtitle">检测出口 IP 纯净度与 Antigravity / Gemini / GPT / Claude Code 可用性</div>
    </div>
  </div>

  <div class="card">
    <label class="label">安装目录</label>
    <div class="path-row">
      <input type="text" class="input" id="dir-input" />
      <button class="btn-sec" id="btn-browse">浏览...</button>
    </div>
    <div class="checks">
      <label><input type="checkbox" id="chk-desktop" checked /> 创建桌面快捷方式与开始菜单项</label>
      <label><input type="checkbox" id="chk-launch" checked /> 安装完成后立即启动节点体检助手</label>
    </div>
    <div class="tip">说明：若已安装过旧版本，将自动停止旧进程并覆盖更新程序文件，您的历史记录与个人配置会完整保留。</div>
  </div>

  <div class="footer">
    <div class="track"><div class="fill" id="bar"></div></div>
    <div class="action-row">
      <span class="status" id="status-text">准备就绪，点击「立即安装」开始</span>
      <button class="btn-pri" id="btn-install">立即安装</button>
    </div>
  </div>

  <script>
    window.addEventListener("pywebviewready", async () => {
      const defDir = await window.pywebview.api.get_default_dir();
      document.getElementById("dir-input").value = defDir;
    });

    document.getElementById("btn-browse").addEventListener("click", async () => {
      const chosen = await window.pywebview.api.choose_dir(document.getElementById("dir-input").value);
      if (chosen) document.getElementById("dir-input").value = chosen;
    });

    document.getElementById("btn-install").addEventListener("click", async () => {
      const btn = document.getElementById("btn-install");
      btn.disabled = true;
      btn.textContent = "安装中...";
      const dir = document.getElementById("dir-input").value.trim();
      const desktop = document.getElementById("chk-desktop").checked;
      const launch = document.getElementById("chk-launch").checked;
      await window.pywebview.api.start_install(dir, desktop, launch);
    });

    window.updateProgress = (pct, msg, state) => {
      document.getElementById("bar").style.width = pct + "%";
      const st = document.getElementById("status-text");
      st.textContent = msg;
      st.className = "status" + (state ? " " + state : "");
      if (state === "ok") {
        const btn = document.getElementById("btn-install");
        btn.disabled = false;
        btn.textContent = "完成并关闭";
        btn.onclick = () => window.pywebview.api.close_installer();
      } else if (state === "err") {
        const btn = document.getElementById("btn-install");
        btn.disabled = false;
        btn.textContent = "重试安装";
      }
    };
  </script>
</body>
</html>
"""


class InstallerApi:
    def __init__(self) -> None:
        self.window: webview.Window | None = None

    def get_default_dir(self) -> str:
        return str(Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Programs" / "NodeHealthMonitor")

    def choose_dir(self, current: str) -> str:
        if not self.window:
            return ""
        res = self.window.create_file_dialog(webview.FOLDER_DIALOG, directory=current or self.get_default_dir())
        if res and len(res) > 0:
            return str(res[0])
        return ""

    def close_installer(self) -> None:
        if self.window:
            self.window.destroy()

    def _emit(self, pct: int, msg: str, state: str = "") -> None:
        if self.window:
            js = f"window.updateProgress({pct}, {json.dumps(msg)}, {json.dumps(state)})"
            try:
                self.window.evaluate_js(js)
            except Exception:
                pass

    def start_install(self, target: str, desktop: bool, launch: bool) -> None:
        threading.Thread(
            target=self._do_install,
            args=(target, desktop, launch),
            daemon=True,
        ).start()

    def _do_install(self, target: str, desktop: bool, launch: bool) -> None:
        try:
            target_dir = Path(target)
            target_dir.mkdir(parents=True, exist_ok=True)
            payload = _resource_path("payload.zip")
            if not payload.exists():
                raise FileNotFoundError(f"未找到安装包数据: {payload}")

            self._emit(8, "正在检查并关闭旧版后台进程...")
            _stop_running_app()

            self._emit(15, "正在解压并更新程序文件...")
            with zipfile.ZipFile(payload, "r") as zf:
                members = zf.infolist()
                total = max(1, len(members))
                for idx, m in enumerate(members, 1):
                    zf.extract(m, target_dir)
                    if idx % 20 == 0 or idx == total:
                        pct = 15 + int(idx / total * 72)
                        self._emit(pct, f"正在安装文件 ({idx}/{total})...")

            exe_path = target_dir / "节点体检助手.exe"
            old_exe = target_dir / "NodeHealthMonitor.exe"
            if old_exe.exists() and old_exe != exe_path:
                try:
                    old_exe.unlink()
                except Exception:
                    pass
            self._emit(92, "正在创建快捷方式...")
            start_menu = (
                Path(os.environ.get("APPDATA", Path.home()))
                / "Microsoft"
                / "Windows"
                / "Start Menu"
                / "Programs"
                / "节点体检助手.lnk"
            )
            _create_shortcut(exe_path, start_menu, target_dir)

            if desktop:
                desktop_lnk = Path.home() / "Desktop" / "节点体检助手.lnk"
                _create_shortcut(exe_path, desktop_lnk, target_dir)

            if launch and exe_path.exists():
                subprocess.Popen([str(exe_path)], cwd=str(target_dir))

            self._emit(100, "安装完成！已自动覆盖更新并保留个人配置。", "ok")
        except Exception as exc:
            self._emit(0, f"安装失败：{exc}", "err")


def main() -> None:
    api = InstallerApi()
    win = webview.create_window(
        title="节点体检助手 · 安装向导",
        html=INSTALLER_HTML,
        js_api=api,
        width=580,
        height=420,
        resizable=False,
    )
    api.window = win
    webview.start(gui="edgechromium")


if __name__ == "__main__":
    main()
