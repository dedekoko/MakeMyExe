<#
.SYNOPSIS
Proof run: builds proof\hello.py with --windowed --onefile twice (official bootloader, then the one built
here), runs both, scans both with Defender, and writes proof\out\results.json.

Needs a finished scripts\build-bootloader.ps1 run for the same version. It measures only; it promises nothing
about Defender's verdict.

.PARAMETER PyInstallerVersion  Version folder under dist\ and work\ (default 6.22.3).
.PARAMETER NoWindow            Do not open the progress window.
#>
param(
    [string]$PyInstallerVersion = '6.22.3',
    [switch]$NoWindow
)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
. (Join-Path $root 'scripts\progress.ps1')
$ver = $PyInstallerVersion
$out = Join-Path $PSScriptRoot 'out'
$officialWhl = (Get-ChildItem (Join-Path $root "work\$ver\official\*.whl") -ErrorAction SilentlyContinue | Select-Object -First 1).FullName
$log = Join-Path $out 'prove.log'
$py = (& py -3.12 -c 'import sys; print(sys.executable)').Trim()

<# Runs a native command into the log; throws on a non-zero exit code. #>
function Invoke-Logged([string]$What, [scriptblock]$Cmd) {
    Add-Content $log "=== $What ($(Get-Date -Format 'HH:mm:ss'))" -Encoding utf8
    $ErrorActionPreference = 'Continue'
    & $Cmd 2>&1 | ForEach-Object { Add-Content -Path $log -Value "$_" -Encoding utf8 }
    if ($LASTEXITCODE -ne 0) { throw "$What failed (exit $LASTEXITCODE). See $log" }
}

<# Builds hello.exe in its own venv and returns the exe path. #>
function Build-Hello([string]$Kind) {
    $venv = Join-Path $out "venv-$Kind"
    $vpy = Join-Path $venv 'Scripts\python.exe'
    Invoke-Logged "venv $Kind" { & $py -m venv $venv }
    if ($Kind -eq 'official') {
        Invoke-Logged 'install official wheel' { & $vpy -m pip install --disable-pip-version-check $officialWhl }
    }
    else {
        Invoke-Logged 'install built wheel' { & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root 'scripts\install-into.ps1') -Python $vpy -PyInstallerVersion $ver }
    }
    $name = "hello-$Kind"
    Invoke-Logged "pyinstaller $Kind" {
        & $vpy -m PyInstaller --noconfirm --clean --onefile --windowed --name $name `
            --distpath (Join-Path $out 'dist') --workpath (Join-Path $out "build-$Kind") --specpath (Join-Path $out "build-$Kind") `
            (Join-Path $PSScriptRoot 'hello.py')
    }
    return (Join-Path $out "dist\$name.exe")
}

<# Runs the exe with a marker file; returns the marker text or an error note. #>
function Test-Run([string]$Exe) {
    if (-not (Test-Path $Exe)) { return 'MISSING (exe not found after build - quarantined?)' }
    $marker = Join-Path $out ("marker-" + [IO.Path]::GetFileNameWithoutExtension($Exe) + '.txt')
    Remove-Item $marker -ErrorAction SilentlyContinue
    $env:MME_MARKER = $marker
    $p = Start-Process $Exe -PassThru -Wait
    Remove-Item Env:MME_MARKER
    if ((Test-Path $marker)) { return "exit=$($p.ExitCode) marker='$(Get-Content $marker -Raw)'" }
    return "exit=$($p.ExitCode) NO MARKER"
}

<# Scans with defender-scan.ps1; returns @{code; line}. #>
function Invoke-Scan([string]$Exe) {
    if (-not (Test-Path $Exe)) { return @{ code = 'n/a'; line = 'exe missing' } }
    $ErrorActionPreference = 'Continue'
    $o = & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root 'scripts\defender-scan.ps1') -Path $Exe 2>&1 | ForEach-Object { "$_" }
    $code = $LASTEXITCODE
    $o | ForEach-Object { Add-Content -Path $log -Value $_ -Encoding utf8 }
    return @{ code = $code; line = ($o | Where-Object { $_ -like 'DEFENDER:*' } | Select-Object -Last 1) }
}

if (-not $officialWhl) { Write-Host "Run scripts\build-bootloader.ps1 -PyInstallerVersion $ver first." -ForegroundColor Red; exit 1 }
if (Test-Path $out) { Remove-Item -Recurse -Force $out }
New-Item -ItemType Directory -Force $out | Out-Null
Set-Content $log "MakeMyExe proof $ver - $(Get-Date -Format s)" -Encoding utf8

Start-Progress -File (Join-Path $root 'progress\prove.status') -NoWindow:$NoWindow -Title "Proof $ver" -Stages @(
    @{ Label = 'Build hello.exe with OFFICIAL bootloader'; Expect = 4 },
    @{ Label = 'Build hello.exe with BUILT bootloader'; Expect = 4 },
    @{ Label = 'Run both exes'; Expect = 1 },
    @{ Label = 'Defender scan both exes'; Expect = 3 }
)
$stage = 0
try {
    $stage = 1; Set-Stage 1 running; $exeOfficial = Build-Hello 'official'; Set-Stage 1 done
    $stage = 2; Set-Stage 2 running; $exeBuilt = Build-Hello 'built'; Set-Stage 2 done
    $stage = 3; Set-Stage 3 running
    $runOfficial = Test-Run $exeOfficial
    $runBuilt = Test-Run $exeBuilt
    Set-Stage 3 done
    $stage = 4; Set-Stage 4 running
    $scanOfficial = Invoke-Scan $exeOfficial
    $scanBuilt = Invoke-Scan $exeBuilt
    Set-Stage 4 done
    Stop-Progress done

    $result = [ordered]@{
        date               = (Get-Date -Format s)
        pyinstaller        = $ver
        defender_platform  = (Get-MpComputerStatus -ErrorAction SilentlyContinue).AMProductVersion
        defender_signature = (Get-MpComputerStatus -ErrorAction SilentlyContinue).AntivirusSignatureVersion
        official           = [ordered]@{ exe = $exeOfficial; sha256 = (Get-FileHash $exeOfficial -ErrorAction SilentlyContinue).Hash; run = $runOfficial; scan_exit = $scanOfficial.code; scan = $scanOfficial.line }
        built              = [ordered]@{ exe = $exeBuilt; sha256 = (Get-FileHash $exeBuilt -ErrorAction SilentlyContinue).Hash; run = $runBuilt; scan_exit = $scanBuilt.code; scan = $scanBuilt.line }
    }
    $result | ConvertTo-Json -Depth 4 | Set-Content (Join-Path $out 'results.json') -Encoding utf8
    $result | ConvertTo-Json -Depth 4 | Out-Host
    exit 0
}
catch {
    if ($stage) { Set-Stage $stage failed }
    Stop-Progress failed
    Write-Host "FAILED: $_" -ForegroundColor Red
    exit 1
}
