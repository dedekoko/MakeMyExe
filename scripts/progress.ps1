# Progress-window helpers shared by the build and proof scripts (dot-source this file).
# Writes the stage file read by ~/.claude/tools/watch-progress/watch-progress.sh:
#   N|total|label|state|start=HH:MM:SS|expect=MIN
# Labels are English on purpose: Arabic shows reversed in the Windows console.

$script:ProgressFile = $null
$script:ProgressStages = @()

<#
.SYNOPSIS
Creates the stage file and opens the progress window (unless -NoWindow).
.PARAMETER File   Stage file path.
.PARAMETER Stages Array of @{Label=..; Expect=minutes}.
#>
function Start-Progress([string]$File, [object[]]$Stages, [switch]$NoWindow, [string]$Title = 'MakeMyExe') {
    $script:ProgressFile = $File
    $script:ProgressStages = @($Stages | ForEach-Object { [pscustomobject]@{ Label = $_.Label; Expect = $_.Expect; State = 'pending'; Start = '' } })
    New-Item -ItemType Directory -Force (Split-Path $File) | Out-Null
    Write-ProgressFile
    $watch = Join-Path $HOME '.claude\tools\watch-progress\watch-progress.sh'
    $bash = 'C:\Program Files\Git\bin\bash.exe'
    if (-not $NoWindow -and (Test-Path $watch) -and (Test-Path $bash)) {
        $env:WATCH_TITLE = $Title
        $env:ZM_WATCH_SECONDS = '5'
        # -WorkingDirectory $HOME: the window must not hold the caller's folder (it could be work\, which the next build deletes).
        Start-Process $bash -WorkingDirectory $HOME -ArgumentList @('-c', "bash '$($watch -replace '\\','/')' '$($File -replace '\\','/')'; read -p 'Press Enter to close'") | Out-Null
    }
}

<# Marks stage N (1-based) as running, done or failed. #>
function Set-Stage([int]$N, [ValidateSet('running', 'done', 'failed')][string]$State) {
    if (-not $script:ProgressFile) { return }
    $s = $script:ProgressStages[$N - 1]
    if ($State -eq 'running') { $s.Start = (Get-Date -Format 'HH:mm:ss') }
    $s.State = $State
    Write-ProgressFile
}

<# Appends the closing line so the window stops. #>
function Stop-Progress([string]$State = 'done') {
    if (-not $script:ProgressFile) { return }
    Write-ProgressFile
    Add-Content -Path $script:ProgressFile -Value "ALL|$($script:ProgressStages.Count)|finished|$State" -Encoding ascii
}

function Write-ProgressFile {
    $total = $script:ProgressStages.Count
    $i = 0
    $lines = foreach ($s in $script:ProgressStages) {
        $i++
        $line = "$i|$total|$($s.Label)|$($s.State)"
        if ($s.Start) { $line += "|start=$($s.Start)" }
        if ($s.Expect) { $line += "|expect=$($s.Expect)" }
        $line
    }
    Set-Content -Path $script:ProgressFile -Value $lines -Encoding ascii
}
