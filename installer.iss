; Inno Setup script for AC Track Upgrader.
; Build: "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" installer.iss
; (after: python -m PyInstaller --noconfirm --clean --windowed --name ACTrackUpgrader
;         --icon app.ico --add-data "app.ico;." --add-data "ui;ui" --collect-all webview app.py)

#define AppName "AC Track Upgrader"
#define AppVersion "2.4"
#define AppExe "ACTrackUpgrader.exe"

[Setup]
AppId={{6F1B7C1E-4E0A-4C55-9C2E-AC7A0C0E5A11}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=ac-track-upgrade
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=installer-output
OutputBaseFilename=ACTrackUpgrader-Setup
SetupIconFile=app.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop icon"; GroupDescription: "Shortcuts:"

[Files]
Source: "dist\ACTrackUpgrader\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "README.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "Start {#AppName}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}"
; settings and the window's web cache (track and pack backups live in your AC folders)
Type: filesandordirs; Name: "{userappdata}\ACTrackUpgrader"

[Messages]
FinishedLabel=Setup has installed [name] on your computer.%n%nUninstalling the app does not undo track upgrades or graphics pack updates. To put things back first, use "Undo all" on the Tracks page and "Restore previous" on the Graphics packs page.
