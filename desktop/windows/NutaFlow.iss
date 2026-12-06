#define MyAppName "NutaFlow"
#define MyAppVersion "2.83.0"
#define MyAppPublisher "NutaStack"
#define MyAppExeName "NutaFlow.exe"

[Setup]
AppId={{813E9A99-F71A-42F4-997D-0AA1099A6F2B}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\NutaStack\NutaFlow
DefaultGroupName=NutaStack
OutputDir=..\..\dist
OutputBaseFilename=NutaFlow-Setup-x64
Compression=lzma2
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest

[Files]
Source: "..\..\dist\NutaFlow\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Desktop-Verknüpfung erstellen"

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "NutaFlow starten"; Flags: nowait postinstall skipifsilent
