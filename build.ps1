# Builds ACTrackUpgrader.exe and the setup installer.
# Usage: powershell -ExecutionPolicy Bypass -File build.ps1
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$version = (Select-String -Path app.py -Pattern 'VERSION = "([\d.]+)"').Matches[0].Groups[1].Value
Write-Host "Building AC Track Upgrader $version"

python tests\run_tests.py
if ($LASTEXITCODE -ne 0) { throw "Tests failed" }

python -m PyInstaller --noconfirm --clean --windowed --name ACTrackUpgrader `
    --icon app.ico --version-file version_info.txt `
    --add-data "app.ico;." --add-data "ui;ui" --collect-all webview app.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

$iscc = "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
if (-not (Test-Path $iscc)) { $iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" }
& $iscc /Q "/DAppVersion=$version" installer.iss
if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed" }

$setup = "installer-output\ACTrackUpgrader-Setup-$version.exe"
$hash = (Get-FileHash $setup -Algorithm SHA256).Hash
"$hash  ACTrackUpgrader-Setup-$version.exe" | Set-Content "$setup.sha256" -Encoding ascii
Write-Host "Built $setup"
Write-Host "SHA-256 $hash"
