; Inno Setup 6 安装脚本：生成标准 Windows 安装包
[Setup]
AppId={{8D7A4F2E-91B5-4C7A-9F31-6B2C3E1D4A90}
AppName=节点体检助手 (VPN Node Health Monitor)
AppVersion=1.0.0
AppPublisher=muxin-liu
DefaultDirName={localappdata}\Programs\NodeHealthMonitor
DefaultGroupName=节点体检助手
OutputDir=..\dist
OutputBaseFilename=VPN-Node-Health-Monitor-Setup
SetupIconFile=..\assets\app.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "附加选项:"

[Files]
Source: "..\dist\NodeHealthMonitor\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\节点体检助手"; Filename: "{app}\NodeHealthMonitor.exe"
Name: "{autodesktop}\节点体检助手"; Filename: "{app}\NodeHealthMonitor.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\NodeHealthMonitor.exe"; Description: "立即运行节点体检助手"; Flags: nowait postinstall skipifsilent
