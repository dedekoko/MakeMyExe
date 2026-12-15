<#
.SYNOPSIS
Scans a file or folder with Microsoft Defender (MpCmdRun.exe) and returns a clear result.

.DESCRIPTION
Runs `MpCmdRun.exe -Scan -ScanType 3 -File <path>` with the newest Defender platform found on this machine.
By default it adds -DisableRemediation: Defender reports what it finds but does not quarantine or delete the
file, so the result can be measured and kept. Use -Remediate to let Defender act as usual.
It changes no Defender setting and adds no exclusion.

Exit codes: 0 = clean, 2 = threat found, 1 = the scan could not run or returned an unexpected code.
Prints one final line: "DEFENDER: CLEAN <path>" or "DEFENDER: THREAT <path> :: <detections>" or "DEFENDER: ERROR ...".

.PARAMETER Path       File or folder to scan.
.PARAMETER Remediate  Let Defender quarantine/remove what it finds (default: report only).

.EXAMPLE
powershell -ExecutionPolicy Bypass -File scripts\defender-scan.ps1 -Path dist\TikNagla.exe
#>
param(
    [Parameter(Mandatory = $true)][string]$Path,
    [switch]$Remediate
)
$ErrorActionPreference = 'Stop'

<# Returns the path of the newest MpCmdRun.exe (platform folder first, then Program Files). #>
function Find-MpCmdRun {
    $platform = 'C:\ProgramData\Microsoft\Windows Defender\Platform'
    if (Test-Path $platform) {
        $newest = Get-ChildItem $platform -Directory |
            Where-Object { $_.Name -match '^\d+(\.\d+){1,3}(-\d+)?$' -and (Test-Path (Join-Path $_.FullName 'MpCmdRun.exe')) } |
            Sort-Object { [version]($_.Name -replace '-.*$', '') } -Descending |
            Select-Object -First 1
        if ($newest) { return (Join-Path $newest.FullName 'MpCmdRun.exe') }
    }
    $fallback = Join-Path $env:ProgramFiles 'Windows Defender\MpCmdRun.exe'
    if (Test-Path $fallback) { return $fallback }
    return $null
}

try {
    $target = (Resolve-Path -LiteralPath $Path).Path
}
catch {
    Write-Host "DEFENDER: ERROR path not found: $Path" -ForegroundColor Red
    exit 1
}
$mp = Find-MpCmdRun
if (-not $mp) { Write-Host 'DEFENDER: ERROR MpCmdRun.exe not found' -ForegroundColor Red; exit 1 }

$scanArgs = @('-Scan', '-ScanType', '3', '-File', $target)
if (-not $Remediate) { $scanArgs += '-DisableRemediation' }
Write-Host "MpCmdRun: $mp"
Write-Host "Args: $($scanArgs -join ' ')"

$ErrorActionPreference = 'Continue'
$output = & $mp @scanArgs 2>&1 | ForEach-Object { "$_" }
$code = $LASTEXITCODE
$output | Out-Host

switch ($code) {
    0 { Write-Host "DEFENDER: CLEAN $target" -ForegroundColor Green; exit 0 }
    2 {
        $threats = ($output | Select-String -Pattern 'Threat\s*:\s*(.+)$' | ForEach-Object { $_.Matches[0].Groups[1].Value.Trim() } | Sort-Object -Unique) -join '; '
        if (-not $threats) { $threats = 'see output above' }
        Write-Host "DEFENDER: THREAT $target :: $threats" -ForegroundColor Red
        exit 2
    }
    default { Write-Host "DEFENDER: ERROR MpCmdRun exit code $code" -ForegroundColor Red; exit 1 }
}
