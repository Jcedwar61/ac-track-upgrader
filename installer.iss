; Inno Setup script for AC Track Upgrader.
; Build everything with: powershell -ExecutionPolicy Bypass -File build.ps1

#define AppName "AC Track Upgrader"
#ifndef AppVersion
  #define AppVersion "2.6"
#endif
#define AppExe "ACTrackUpgrader.exe"
#define AppPublisher "Jcedwar61"
#define AppURL "https://github.com/Jcedwar61/ac-track-upgrader"

[Setup]
AppId={{6F1B7C1E-4E0A-4C55-9C2E-AC7A0C0E5A11}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
AppPublisherURL={#AppURL}
AppSupportURL={#AppURL}/issues
AppUpdatesURL={#AppURL}/releases
AppCopyright=Copyright (c) 2026 {#AppPublisher}
VersionInfoVersion={#AppVersion}.0.0
VersionInfoProductName={#AppName}
VersionInfoDescription={#AppName} Setup
; Per-user install: no admin rights, no UAC prompt
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
OutputDir=installer-output
OutputBaseFilename=ACTrackUpgrader-Setup-{#AppVersion}
SetupIconFile=app.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
CloseApplications=yes
RestartApplications=no

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop icon"; GroupDescription: "Shortcuts:"

[Files]
Source: "dist\ACTrackUpgrader\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "LICENSE"; DestDir: "{app}"; Flags: ignoreversion

[InstallDelete]
; files from older versions that are no longer shipped
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"; Comment: "Upgrade Assetto Corsa track graphics"
Name: "{group}\Uninstall {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon; Comment: "Upgrade Assetto Corsa track graphics"

[Run]
Filename: "{app}\{#AppExe}"; Description: "Start {#AppName}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}"
; settings and the window's web cache (track and pack backups live in your AC folders)
Type: filesandordirs; Name: "{userappdata}\ACTrackUpgrader"

[Messages]
FinishedLabel=Setup has installed [name] on your computer.%n%nUninstalling the app does not undo track upgrades or graphics pack updates. To put things back first, use "Undo all" on the Tracks page and "Restore previous" on the Graphics packs page.

[Code]
// Close a running copy before uninstalling, so its files can be removed.
function InitializeUninstall(): Boolean;
var
  Code: Integer;
begin
  // /T also ends the app's WebView2 child processes, which hold its cache folder open
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /T /IM {#AppExe}', '', SW_HIDE, ewWaitUntilTerminated, Code);
  Sleep(500);
  Result := True;
end;

// WebView2 helper processes can take a moment to exit and release the app's
// settings/cache folder, so retry removing it after everything else is gone.
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Dir: String;
  I: Integer;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    Dir := ExpandConstant('{userappdata}\ACTrackUpgrader');
    for I := 1 to 20 do
    begin
      if not DirExists(Dir) then
        Break;
      DelTree(Dir, True, True, True);
      if DirExists(Dir) then
        Sleep(500);
    end;
  end;
end;
