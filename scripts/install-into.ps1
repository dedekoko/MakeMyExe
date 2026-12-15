<#
.SYNOPSIS
Installs the PyInstaller wheel built by build-bootloader.ps1 into another Python environment and proves
that the installed bootloaders are the ones built here.

.PARAMETER Python              python.exe of the target environment (for example <project>\.venv\Scripts\python.exe).
.PARAMETER PyInstallerVersion  Version folder under dist\ (default 6.22.3).
.PARAMETER OutRoot             Folder holding dist\ (default: the repository root).

Exit code 0 only when the install succeeded and every installed bootloader hash equals the built one.

.EXAMPLE
powershell -ExecutionPolicy Bypass -File scripts\install-into.ps1 -Python "D:\proj\.venv\Scripts\python.exe"
#>
param(
    [Parameter(Mandatory = $true)][string]$Python,
    [string]$PyInstallerVersion = '6.22.3',
    [string]$OutRoot = ''
)
$ErrorActionPreference = 'Stop'
$root = if ($OutRoot) { $OutRoot } else { Split-Path $PSScriptRoot }
$dist = Join-Path $root "dist\$PyInstallerVersion"
$whl = Get-ChildItem "$dist\pyinstaller-$PyInstallerVersion-*.whl" -ErrorAction SilentlyContinue | Select-Object -First 1
$manifest = Join-Path $dist 'bootloader-hashes.json'
if (-not $whl -or -not (Test-Path $manifest)) { Write-Host "No built wheel in $dist. Run build-bootloader.ps1 first." -ForegroundColor Red; exit 1 }
if (-not (Test-Path $Python)) { Write-Host "Python not found: $Python" -ForegroundColor Red; exit 1 }

$ErrorActionPreference = 'Continue'
# --force-reinstall replaces an official PyInstaller of the same version; --no-deps keeps its other packages as they are.
& $Python -m pip install --disable-pip-version-check --force-reinstall --no-deps $whl.FullName
if ($LASTEXITCODE -ne 0) { Write-Host 'pip install failed' -ForegroundColor Red; exit 1 }
# Dependencies of PyInstaller that may be missing in a fresh environment (already-satisfied ones are left alone).
& $Python -m pip install --disable-pip-version-check $whl.FullName
if ($LASTEXITCODE -ne 0) { Write-Host 'pip install (dependencies) failed' -ForegroundColor Red; exit 1 }

$bootDir = (& $Python -I -c "import os, PyInstaller; print(os.path.join(os.path.dirname(PyInstaller.__file__), 'bootloader', 'Windows-64bit-intel'))").Trim()
& $Python -I (Join-Path $PSScriptRoot 'bootloader_hashes.py') installed $bootDir $manifest
if ($LASTEXITCODE -ne 0) { Write-Host 'INSTALLED BOOTLOADER IS NOT THE BUILT ONE' -ForegroundColor Red; exit 1 }
Write-Host "OK: built bootloader installed in $bootDir" -ForegroundColor Green
exit 0
