<#
.SYNOPSIS
Builds release\MakeMyExe.exe with MakeMyExe's own source-built bootloader, scans it, smoke-tests it, then
makes release\MakeMyExe-Setup-<version>.exe with the new exe's own `setup` command (which scans the installer).

.DESCRIPTION
Every build raises PATCH in version.json (-KeepVersion rebuilds the same number, -Bump minor|major for the
higher parts). The user's saved settings (%APPDATA%\MakeMyExe\settings.json) become the bundled defaults,
except machine-specific keys (base_python, output_dir, iscc_path). The Setup needs Inno Setup 6.

.PARAMETER KeepVersion         Rebuild with the current version number.
.PARAMETER Bump                minor or major instead of patch.
.PARAMETER PyInstallerVersion  PyInstaller (and bootloader) version used to build the exe (default 6.22.3).
.PARAMETER NoWindow            Do not open the progress window.

.EXAMPLE
powershell -ExecutionPolicy Bypass -File scripts\build-exe.ps1
#>
param(
    [switch]$KeepVersion,
    [ValidateSet('', 'minor', 'major')][string]$Bump = '',
    [string]$PyInstallerVersion = '6.22.3',
    [switch]$NoWindow
)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
. (Join-Path $PSScriptRoot 'progress.ps1')
$stageDir = Join-Path $root 'work\exe'
$log = Join-Path $stageDir 'build-exe.log'
$venv = Join-Path $root '.venv-build'
$vpy = Join-Path $venv 'Scripts\python.exe'
$release = Join-Path $root 'release'
$exe = Join-Path $release 'MakeMyExe.exe'
$env:VSCMD_SKIP_SENDTELEMETRY = '1'

<# Runs a native command into the log; throws on a non-zero exit code. #>
function Invoke-Logged([string]$What, [scriptblock]$Cmd) {
    Add-Content $log "=== $What ($(Get-Date -Format 'HH:mm:ss'))" -Encoding utf8
    $ErrorActionPreference = 'Continue'
    & $Cmd 2>&1 | ForEach-Object { $line = "$_"; Add-Content -Path $log -Value $line -Encoding utf8; $line } | Out-Host
    if ($LASTEXITCODE -ne 0) { throw "$What failed (exit $LASTEXITCODE). See $log" }
}

<# Returns the next version string: patch +1, or minor/major per -Bump, or unchanged with -KeepVersion. #>
function Get-NextVersion([string]$Current) {
    $p = $Current.Split('.') | ForEach-Object { [int]$_ }
    if ($KeepVersion) { return $Current }
    switch ($Bump) {
        'major' { return "$($p[0] + 1).0.0" }
        'minor' { return "$($p[0]).$($p[1] + 1).0" }
        default { return "$($p[0]).$($p[1]).$($p[2] + 1)" }
    }
}

New-Item -ItemType Directory -Force $stageDir, $release | Out-Null
Set-Content $log "MakeMyExe exe build - $(Get-Date -Format s)" -Encoding utf8
Start-Progress -File (Join-Path $root 'progress\build-exe.status') -NoWindow:$NoWindow -Title 'MakeMyExe.exe' -Stages @(
    @{ Label = 'Version number'; Expect = 1 },
    @{ Label = "Bootloader $PyInstallerVersion (build if missing)"; Expect = 3 },
    @{ Label = 'Build venv + source-built bootloader'; Expect = 4 },
    @{ Label = 'Bundled defaults from saved settings'; Expect = 1 },
    @{ Label = 'PyInstaller --onefile'; Expect = 4 },
    @{ Label = 'Defender scan'; Expect = 2 },
    @{ Label = 'Smoke test (--version)'; Expect = 1 },
    @{ Label = 'Setup installer + Defender scan'; Expect = 2 }
)
$stage = 0
try {
    # 1. Version
    $stage = 1; Set-Stage 1 running
    $vfile = Join-Path $root 'version.json'
    $current = (Get-Content $vfile -Raw | ConvertFrom-Json).version
    $version = Get-NextVersion $current
    Set-Content $vfile "{ `"version`": `"$version`" }" -Encoding ascii
    Add-Content $log "version $current -> $version" -Encoding utf8
    Set-Stage 1 done

    # 2. Bootloader
    $stage = 2; Set-Stage 2 running
    if (-not (Test-Path (Join-Path $root "dist\$PyInstallerVersion\bootloader-hashes.json"))) {
        Invoke-Logged 'build bootloader' { & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'build-bootloader.ps1') -PyInstallerVersion $PyInstallerVersion -NoWindow }
    }
    Set-Stage 2 done

    # 3. Build venv
    $stage = 3; Set-Stage 3 running
    if (-not (Test-Path $vpy)) { Invoke-Logged 'venv' { & py -3.12 -m venv $venv } }
    Invoke-Logged 'requirements' { & $vpy -m pip install --disable-pip-version-check -q -r (Join-Path $root 'requirements.txt') }
    Invoke-Logged 'install bootloader' { & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'install-into.ps1') -Python $vpy -PyInstallerVersion $PyInstallerVersion }
    Set-Stage 3 done

    # 4. Defaults = defaults.json overlaid with the saved settings, minus machine-specific keys
    $stage = 4; Set-Stage 4 running
    $defaults = Get-Content (Join-Path $root 'makemyexe\defaults.json') -Raw | ConvertFrom-Json
    $saved = Join-Path $env:APPDATA 'MakeMyExe\settings.json'
    if (Test-Path $saved) {
        $s = Get-Content $saved -Raw | ConvertFrom-Json
        foreach ($p in $s.PSObject.Properties) {
            if ($p.Name -in 'base_python', 'output_dir', 'iscc_path') { continue }
            if ($defaults.PSObject.Properties.Name -contains $p.Name) { $defaults.($p.Name) = $p.Value }
        }
        Add-Content $log "defaults overlaid from $saved" -Encoding utf8
    }
    # No BOM: Set-Content -Encoding utf8 in Windows PowerShell 5.1 adds one.
    [IO.File]::WriteAllText((Join-Path $stageDir 'defaults.json'), ($defaults | ConvertTo-Json), (New-Object Text.UTF8Encoding $false))
    $parts = $version.Split('.')
    @"
VSVersionInfo(
  ffi=FixedFileInfo(filevers=($($parts[0]), $($parts[1]), $($parts[2]), 0), prodvers=($($parts[0]), $($parts[1]), $($parts[2]), 0)),
  kids=[StringFileInfo([StringTable('040904B0', [
    StringStruct('CompanyName', 'dedekoko'),
    StringStruct('FileDescription', 'MakeMyExe - build Python programs with a source-built PyInstaller bootloader'),
    StringStruct('FileVersion', '$version'),
    StringStruct('ProductName', 'MakeMyExe'),
    StringStruct('ProductVersion', '$version'),
    StringStruct('OriginalFilename', 'MakeMyExe.exe')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])]
)
"@ | Set-Content (Join-Path $stageDir 'file_version.txt') -Encoding utf8
    Set-Stage 4 done

    # 5. PyInstaller
    $stage = 5; Set-Stage 5 running
    $pkg = Join-Path $root 'makemyexe'
    Invoke-Logged 'pyinstaller' {
        & $vpy -m PyInstaller --noconfirm --clean --onefile --windowed --name MakeMyExe `
            --icon (Join-Path $pkg 'app.ico') --version-file (Join-Path $stageDir 'file_version.txt') `
            --distpath $release --workpath (Join-Path $stageDir 'build') --specpath $stageDir `
            --collect-data sv_ttk `
            --add-data "$pkg\locales;makemyexe\locales" --add-data "$pkg\icons;makemyexe\icons" `
            --add-data "$pkg\app.ico;makemyexe" --add-data "$stageDir\defaults.json;makemyexe" `
            --add-data "$root\version.json;." `
            --add-data "$root\scripts\build-bootloader.ps1;scripts" --add-data "$root\scripts\install-into.ps1;scripts" `
            --add-data "$root\scripts\defender-scan.ps1;scripts" --add-data "$root\scripts\progress.ps1;scripts" `
            --add-data "$root\scripts\bootloader_hashes.py;scripts" `
            (Join-Path $root 'run_makemyexe.py')
    }
    Set-Stage 5 done

    # 6. Defender
    $stage = 6; Set-Stage 6 running
    $ErrorActionPreference = 'Continue'
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'defender-scan.ps1') -Path $exe 2>&1 | ForEach-Object { "$_" } | Tee-Object -Variable scanOut | Out-Host
    $scanCode = $LASTEXITCODE
    $ErrorActionPreference = 'Stop'
    $scanOut | ForEach-Object { Add-Content -Path $log -Value $_ -Encoding utf8 }
    Set-Stage 6 ($(if ($scanCode -eq 0) { 'done' } else { 'failed' }))

    # 7. Smoke test
    $stage = 7; Set-Stage 7 running
    $ErrorActionPreference = 'Continue'
    # Piping makes PowerShell wait for the windowed exe and keeps its exit code.
    $out = & $exe --version 2>&1 | Out-String
    if ($out.Trim() -ne "MakeMyExe $version") { throw "smoke test: expected 'MakeMyExe $version', got '$($out.Trim())'" }
    # `info` loads the bundled defaults, strings and settings: catches broken resources --version never touches.
    $info = & $exe info 2>&1 | Out-String
    if ($LASTEXITCODE -ne 0 -or -not $info.Contains("`"version`": `"$version`"")) { throw "smoke test: info failed: $info" }
    $ErrorActionPreference = 'Stop'
    Set-Stage 7 done

    # 8. Setup: made by the new exe itself (dogfooding the feature), with PATH so `MakeMyExe` works anywhere
    $stage = 8; Set-Stage 8 running
    $ErrorActionPreference = 'Continue'
    & $exe setup $exe --name MakeMyExe --app-version $version --publisher dedekoko --add-to-path --out $release `
        --icon (Join-Path $root 'makemyexe\app.ico') 2>&1 | ForEach-Object { "$_" } | Tee-Object -Variable setupOut | Out-Host
    $setupCode = $LASTEXITCODE
    $ErrorActionPreference = 'Stop'
    $setupOut | ForEach-Object { Add-Content -Path $log -Value $_ -Encoding utf8 }
    $setup = Join-Path $release "MakeMyExe-Setup-$version.exe"
    if ($setupCode -eq 1 -or -not (Test-Path $setup)) { throw "setup failed (exit $setupCode). See $log" }
    Set-Stage 8 ($(if ($setupCode -eq 0) { 'done' } else { 'failed' }))
    Stop-Progress done

    Write-Host ''
    Write-Host "OK: $exe ($version)"
    Write-Host "SHA256: $((Get-FileHash $exe).Hash)"
    Write-Host "SETUP: $setup"
    Write-Host "SHA256: $((Get-FileHash $setup).Hash)"
    Write-Host "Defender exit codes: exe $scanCode, setup $setupCode"
    exit $(if ($scanCode -eq 0 -and $setupCode -eq 0) { 0 } else { 2 })
}
catch {
    if ($stage) { Set-Stage $stage failed }
    Stop-Progress failed
    Write-Host "FAILED: $_" -ForegroundColor Red
    exit 1
}
