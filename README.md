# VPN Node Health Monitor（节点体检助手）

一款轻量、通用、不绑定任何梯子客户端的 Windows 11 桌面端网络节点体检工具。实时监控当前出口 IP 纯净度与 **Antigravity / Gemini / ChatGPT (GPT) / Claude Code** 真实可用性，当节点 IP 变脏或地区受限时主动弹窗提醒切换节点。

## 核心特性

- **状态栏红绿黄三灯常驻**：系统托盘直观显示红/黄/绿三色信号灯，悬停即可查看当前出口 IP、地区与健康分。
- **独立桌面软件（Win11 Fluent 云母风）**：内置 WebView2 桌面窗口，支持 **跟随系统 / 浅色 / 深色** 主题切换，关闭窗口可最小化到托盘后台监控。
- **完全通用、不绑定梯子**：自动读取 Windows 系统代理，未开系统代理时自动跟随 TUN/默认网卡，也支持手动指定 HTTP / SOCKS5 代理。
- **一键开关观测服务**：在首页直接控制是否观测 **Antigravity、Gemini、ChatGPT (GPT)、Claude Code**（支持自动识别本机已安装软件）。
- **透明评分与避坑库**：公开展示健康分（0–100）与滥用分（0–100）扣分明细；自动沉淀“已知脏 IP 避坑库”，切回脏 IP 秒级预警。

---

## 下载与使用方式

### 方式一：开箱即用（无需安装 Python，推荐普通用户）
前往本仓库右侧 **[Releases](../../releases)** 页面下载对应版本：
- **标准安装版（`VPN-Node-Health-Monitor-Setup.exe`）**：双击按向导安装，自动创建桌面快捷方式与开始菜单项。
- **绿色便携版（`VPN-Node-Health-Monitor-Portable-win64.zip`）**：解压后直接双击 `NodeHealthMonitor.exe` 即可运行。

### 方式二：源码运行（开发者 / 自定义修改）
需要本机已安装 **Python 3.10+**（Windows 10/11）：

```powershell
git clone https://github.com/muxin-liu/VPN-Node-Health-Monitor.git
cd VPN-Node-Health-Monitor

python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python main.py
```

也可以直接双击根目录下的 `启动节点体检助手.bat` 静默启动。
