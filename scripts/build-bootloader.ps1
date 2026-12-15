<#
.SYNOPSIS
Builds the PyInstaller bootloader from the official source with MSVC and packs it into a wheel.

.DESCRIPTION
1. Downloads the PyInstaller source (sdist) and the official Windows wheel of the same version from PyPI.
2. Deletes the prebuilt bootloaders shipped in the source, then builds new ones with `waf all` (MSVC, x64).
3. Builds a wheel from that source tree.
4. Compares the SHA-256 of every bootloader with the official wheel and fails if any is identical or missing.
Output: dist\<version>\pyinstaller-<version>-py3-none-any.whl and bootloader-hashes.json.
(The source build tags the wheel "any"; it carries the Windows x64 bootloaders built here.)

.PARAMETER PyInstallerVersion  PyInstaller version to build (default 6.22.3).
.PARAMETER Python              Python executable that runs waf and pip (default: `py -3.12`).
.PARAMETER NoCfg               Pass --no-cfg to waf (disables Control Flow Guard; see the official docs).
.PARAMETER NoWindow            Do not open the progress window.
.PARAMETER OutRoot             Folder for work\, dist\ and progress\ (default: the repository root).

.EXAMPLE
powershell -ExecutionPolicy Bypass -File scripts\build-bootloader.ps1 -PyInstallerVersion 6.22.3
#>
param(
    [string]$PyInstallerVersion = '6.22.3',
    [string]$Python = '',
    [switch]$NoCfg,
    [switch]$NoWindow,
    [string]$OutRoot = ''
)
$ErrorActionPreference = 'Stop'
$root = if ($OutRoot) { $OutRoot } else { Split-Path $PSScriptRoot }
. (Join-Path $PSScriptRoot 'progress.ps1')

$ver = $PyInstallerVersion
$work = Join-Path $root "work\$ver"
$dist = Join-Path $root "dist\$ver"
$log = Join-Path $work 'build.log'

if (-not $Python) { $Python = (& py -3.12 -c 'import sys; print(sys.executable)').Trim() }
if (-not (Test-Path $Python)) { throw "Python not found: $Python" }
# MSVC otherwise starts vctip.exe (VS telemetry), which stays alive with its working folder inside work\
# and blocks deleting it on the next build.
$env:VSCMD_SKIP_SENDTELEMETRY = '1'

<# Runs a native command, tees output to the log, and throws on a non-zero exit code. #>
function Invoke-Logged([string]$What, [scriptblock]$Cmd) {
    Add-Content $log "=== $What ($(Get-Date -Format 'HH:mm:ss'))"
    # Native tools write progress to stderr; under 'Stop' Windows PowerShell 5.1 would turn that into an error.
    $ErrorActionPreference = 'Continue'
    # Add-Content keeps the log UTF-8 (Tee-Object -Append writes UTF-16 in Windows PowerShell 5.1).
    & $Cmd 2>&1 | ForEach-Object { $line = "$_"; Add-Content -Path $log -Value $line -Encoding utf8; $line } | Out-Host
    if ($LASTEXITCODE -ne 0) { throw "$What failed (exit $LASTEXITCODE). See $log" }
}

Start-Progress -File (Join-Path $root 'progress\build.status') -NoWindow:$NoWindow -Title "Bootloader $ver" -Stages @(
    @{ Label = "Download source + official wheel $ver"; Expect = 3 },
    @{ Label = 'Extract source, remove prebuilt bootloaders'; Expect = 1 },
    @{ Label = 'Build bootloader (waf all, MSVC x64)'; Expect = 6 },
    @{ Label = 'Build wheel'; Expect = 4 },
    @{ Label = 'Verify SHA-256 differs from official'; Expect = 1 }
)
$stage = 0
try {
    if (Test-Path $work) { Remove-Item -Recurse -Force $work }
    New-Item -ItemType Directory -Force $work, $dist | Out-Null
    Set-Content $log "MakeMyExe bootloader build $ver - $(Get-Date -Format s)" -Encoding utf8

    # 1. Download
    $stage = 1; Set-Stage 1 running
    $vs = & "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
    if (-not $vs) { throw 'Visual Studio with C++ x64 tools (Microsoft.VisualStudio.Component.VC.Tools.x86.x64) was not found by vswhere.' }
    Add-Content $log "Visual Studio: $vs"
    Invoke-Logged 'pip download sdist' { & $Python -m pip download --disable-pip-version-check --no-deps --no-binary ':all:' "pyinstaller==$ver" -d "$work\sdist" }
    Invoke-Logged 'pip download official wheel' { & $Python -m pip download --disable-pip-version-check --no-deps --only-binary ':all:' --platform win_amd64 "pyinstaller==$ver" -d "$work\official" }
    Set-Stage 1 done

    # 2. Extract
    $stage = 2; Set-Stage 2 running
    $tgz = Get-ChildItem "$work\sdist\*.tar.gz" | Select-Object -First 1
    # Windows' own bsdtar: GNU tar from Git (if first on PATH) reads "C:" as a remote host.
    Invoke-Logged 'extract' { & "$env:SystemRoot\System32\tar.exe" -xzf $tgz.FullName -C $work }
    $src = Join-Path $work "pyinstaller-$ver"
    $bootOut = Join-Path $src 'PyInstaller\bootloader\Windows-64bit-intel'
    # Remove the prebuilt binaries so only freshly built ones can end up in the wheel.
    Get-ChildItem $bootOut -Filter '*.exe' -ErrorAction SilentlyContinue | Remove-Item -Force
    Set-Stage 2 done

    # 3. Build bootloader. The wscript finds MSVC itself; no Developer Prompt is needed.
    $stage = 3; Set-Stage 3 running
    $wafArgs = @('waf', 'all', '--target-arch=64bit')
    if ($NoCfg) { $wafArgs += '--no-cfg' }
    Push-Location (Join-Path $src 'bootloader')
    try { Invoke-Logged 'waf all' { & $Python @wafArgs } } finally { Pop-Location }
    foreach ($n in 'run.exe', 'run_d.exe', 'runw.exe', 'runw_d.exe') {
        if (-not (Test-Path (Join-Path $bootOut $n))) { throw "waf finished but $n is missing in $bootOut" }
    }
    Set-Stage 3 done

    # 4. Wheel (PYINSTALLER_COMPILE_BOOTLOADER stays unset: the bootloaders built above are packed as they are)
    $stage = 4; Set-Stage 4 running
    Remove-Item Env:PYINSTALLER_COMPILE_BOOTLOADER -ErrorAction SilentlyContinue
    Get-ChildItem $dist -Filter '*.whl' -ErrorAction SilentlyContinue | Remove-Item -Force
    Invoke-Logged 'pip wheel' { & $Python -m pip wheel --disable-pip-version-check --no-deps $src -w $dist }
    $built = Get-ChildItem "$dist\pyinstaller-$ver-*.whl" | Select-Object -First 1
    if (-not $built) { throw "No wheel was produced in $dist" }
    Set-Stage 4 done

    # 5. Verify
    $stage = 5; Set-Stage 5 running
    $official = Get-ChildItem "$work\official\*.whl" | Select-Object -First 1

    Invoke-Logged 'compare hashes' { & $Python -I (Join-Path $PSScriptRoot 'bootloader_hashes.py') compare $built.FullName $official.FullName (Join-Path $dist 'bootloader-hashes.json') }
    Set-Stage 5 done
    Stop-Progress done

    Write-Host ''
    Write-Host "OK: $($built.FullName)"
    Write-Host "Install: powershell -ExecutionPolicy Bypass -File `"$PSScriptRoot\install-into.ps1`" -Python <venv>\Scripts\python.exe -PyInstallerVersion $ver"
    exit 0
}
catch {
    if ($stage) { Set-Stage $stage failed }
    Stop-Progress failed
    Write-Host "FAILED: $_" -ForegroundColor Red
    exit 1
}
