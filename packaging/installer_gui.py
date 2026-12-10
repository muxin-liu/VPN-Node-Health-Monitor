"""Windows 轻量图形化安装向导（内置程序包，支持自定义路径、创建桌面与开始菜单快捷方式）。"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
import zipfile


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
        f'$s.Description = "节点体检助手 (VPN Node Health Monitor)"; '
        f'$s.Save()'
    )
    subprocess.run(
        ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps],
        check=False,
        creationflags=0x08000000,
    )


class InstallerApp:
    def __init__(self) -> None:
        self.root = tk.Tk()
        self.root.title("节点体检助手 · 安装向导")
        self.root.geometry("520x340")
        self.root.resizable(False, False)
        ico = _resource_path("app.ico")
        if ico.exists():
            try:
                self.root.iconbitmap(str(ico))
            except Exception:
                pass

        default_dir = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Programs" / "NodeHealthMonitor"
        self.dir_var = tk.StringVar(value=str(default_dir))
        self.desktop_var = tk.BooleanVar(value=True)
        self.launch_var = tk.BooleanVar(value=True)
        self.status_var = tk.StringVar(value="准备就绪，点击「立即安装」开始")

        self._build_ui()

    def _build_ui(self) -> None:
        pad = {"padx": 22}
        tk.Label(
            self.root,
            text="节点体检助手 (VPN Node Health Monitor) v1.0.0",
            font=("Microsoft YaHei UI", 13, "bold"),
        ).pack(anchor="w", pady=(20, 4), **pad)

        tk.Label(
            self.root,
            text="检测出口 IP 纯净度与 Antigravity / Gemini / GPT / Claude Code 可用性",
            font=("Microsoft YaHei UI", 9),
            fg="#555555",
        ).pack(anchor="w", pady=(0, 18), **pad)

        tk.Label(self.root, text="安装目录：", font=("Microsoft YaHei UI", 9, "bold")).pack(anchor="w", **pad)
        row = tk.Frame(self.root)
        row.pack(fill="x", pady=(6, 14), **pad)
        tk.Entry(row, textvariable=self.dir_var, font=("Microsoft YaHei UI", 9)).pack(side="left", fill="x", expand=True, ipady=3)
        tk.Button(row, text="浏览...", command=self._choose_dir, width=8).pack(side="left", padx=(8, 0))

        tk.Checkbutton(
            self.root, text="创建桌面快捷方式（同时创建开始菜单快捷方式）", variable=self.desktop_var, font=("Microsoft YaHei UI", 9)
        ).pack(anchor="w", **pad)
        tk.Checkbutton(
            self.root, text="安装完成后立即启动节点体检助手", variable=self.launch_var, font=("Microsoft YaHei UI", 9)
        ).pack(anchor="w", pady=(4, 16), **pad)

        self.progress = ttk.Progressbar(self.root, mode="determinate", maximum=100)
        self.progress.pack(fill="x", **pad)
        tk.Label(self.root, textvariable=self.status_var, font=("Microsoft YaHei UI", 9), fg="#666666").pack(anchor="w", pady=(6, 12), **pad)

        btn_row = tk.Frame(self.root)
        btn_row.pack(fill="x", **pad)
        self.install_btn = tk.Button(
            btn_row,
            text="立即安装",
            command=self._start_install,
            bg="#0067C0",
            fg="#FFFFFF",
            font=("Microsoft YaHei UI", 10, "bold"),
            width=14,
            relief="flat",
            pady=5,
        )
        self.install_btn.pack(side="right")

    def _choose_dir(self) -> None:
        chosen = filedialog.askdirectory(initialdir=self.dir_var.get())
        if chosen:
            self.dir_var.set(chosen)

    def _start_install(self) -> None:
        self.install_btn.config(state="disabled")
        threading.Thread(target=self._do_install, daemon=True).start()

    def _do_install(self) -> None:
        try:
            target_dir = Path(self.dir_var.get().strip())
            target_dir.mkdir(parents=True, exist_ok=True)
            payload = _resource_path("payload.zip")
            if not payload.exists():
                raise FileNotFoundError(f"未找到安装包数据: {payload}")

            self.root.after(0, lambda: self.status_var.set("正在解压安装文件..."))
            with zipfile.ZipFile(payload, "r") as zf:
                members = zf.infolist()
                total = max(1, len(members))
                for idx, m in enumerate(members, 1):
                    zf.extract(m, target_dir)
                    if idx % 25 == 0 or idx == total:
                        pct = int(idx / total * 85)
                        self.root.after(0, lambda v=pct: self.progress.configure(value=v))

            exe_path = target_dir / "NodeHealthMonitor.exe"
            self.root.after(0, lambda: self.status_var.set("正在创建快捷方式..."))
            start_menu = Path(os.environ.get("APPDATA", Path.home())) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "节点体检助手.lnk"
            _create_shortcut(exe_path, start_menu, target_dir)

            if self.desktop_var.get():
                desktop = Path.home() / "Desktop" / "节点体检助手.lnk"
                _create_shortcut(exe_path, desktop, target_dir)

            self.root.after(0, lambda: self.progress.configure(value=100))
            self.root.after(0, lambda: self.status_var.set("安装完成！"))

            if self.launch_var.get() and exe_path.exists():
                subprocess.Popen([str(exe_path)], cwd=str(target_dir))

            self.root.after(0, lambda: messagebox.showinfo("安装完成", f"节点体检助手已安装至：\n{target_dir}"))
            self.root.after(0, self.root.destroy)
        except Exception as exc:
            self.root.after(0, lambda e=exc: messagebox.showerror("安装失败", str(e)))
            self.root.after(0, lambda: self.install_btn.config(state="normal"))

    def run(self) -> None:
        self.root.mainloop()


if __name__ == "__main__":
    InstallerApp().run()
