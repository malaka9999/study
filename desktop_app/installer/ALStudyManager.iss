; Inno Setup 6 Installer Script for A/L Study Manager v2.0
; Builds a professional Windows Setup.exe with Start Menu & Desktop shortcuts.
; SQLite database, papers, backups & Google OAuth tokens are stored safely in
; %LOCALAPPDATA%\ALStudyManager so upgrades and uninstalls never erase study data.

#define MyAppName "A/L Study Manager"
#define MyAppVersion "2.0.0"
#define MyAppPublisher "A/L Study Manager Desktop"
#define MyAppExeName "ALStudyManager.exe"

[Setup]
AppId={{8F4C6A91-2D7B-4E3A-9C15-5B8E7A20D942}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} v{#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\ALStudyManager
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\dist_installer
OutputBaseFilename=ALStudyManager-Setup-{#MyAppVersion}
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
RestartApplications=no
VersionInfoVersion=2.0.0.0
VersionInfoProductName={#MyAppName}
VersionInfoDescription={#MyAppName} Windows Desktop Installer

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Additional shortcuts:"

[Files]
; Standalone PyInstaller application folder (EXE + Qt/PySide6 + Google API + templates + assets)
Source: "..\dist\ALStudyManager\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch {#MyAppName}"; Flags: nowait postinstall skipifsilent

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
  begin
    // Intentionally preserve %LOCALAPPDATA%\ALStudyManager so student records,
    // SQLite backups, papers, and Google Calendar links are never lost.
  end;
end;
