<#
.SYNOPSIS
    Optional Windows Task Scheduler setup for AI News Agent (08:00, 14:00, 20:00 local time).
.DESCRIPTION
    Do NOT run this if the GitHub Actions schedule is active — running both shares the same daily API quota.
    Runs with "Start when available" enabled so missed runs catch up when the laptop wakes.
    Shows a Windows notification when finished that opens the generated HTML report.
#>
[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$VenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$RunnerScript = Join-Path $PSScriptRoot "run_with_notification.ps1"

if (-not (Test-Path $VenvPython)) {
    throw "Virtual environment Python not found at $VenvPython. Create .venv and install requirements first."
}

# Helper runner invoked by Task Scheduler (keeps the scheduled action simple and avoids quoting issues).
$runnerBody = @"
`$ErrorActionPreference = 'Continue'
`$ProjectRoot = '$ProjectRoot'
Set-Location `$ProjectRoot
& '$VenvPython' -m news_agent run
`$exitCode = `$LASTEXITCODE

# Find the newest HTML report generated inside this project's reports\ directory
`$ReportsDir = Join-Path `$ProjectRoot 'reports'
`$Latest = Get-ChildItem -Path `$ReportsDir -Filter '*.html' -ErrorAction SilentlyContinue |
    Sort-Object LastWriteTime -Descending |
    Select-Object -First 1

if (`$Latest) {
    `$uri = ([System.Uri]`$Latest.FullName).AbsoluteUri
    try {
        [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
        [Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null
        `$title = if (`$exitCode -eq 0) { 'AI News Digest Ready' } else { 'AI News Digest Completed with Warnings' }
        `$body = [System.Security.SecurityElement]::Escape(`$Latest.Name)
        `$xmlStr = "<toast activationType='protocol' launch='`$uri'><visual><binding template='ToastGeneric'><text>`$title</text><text>Click to open `$body</text></binding></visual></toast>"
        `$xml = New-Object Windows.Data.Xml.Dom.XmlDocument
        `$xml.LoadXml(`$xmlStr)
        `$toast = [Windows.UI.Notifications.ToastNotification]::new(`$xml)
        [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('Windows PowerShell').Show(`$toast)
    } catch {
        Write-Host "Report ready: `$(`$Latest.FullName)"
    }
}
exit `$exitCode
"@
Set-Content -Path $RunnerScript -Value $runnerBody -Encoding UTF8

$Schedule = @(
    @{ Name = "AI-News-Agent-Morning";   Time = "08:00" },
    @{ Name = "AI-News-Agent-Afternoon"; Time = "14:00" },
    @{ Name = "AI-News-Agent-Evening";   Time = "20:00" }
)

$Settings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -DontStopIfGoingOnBatteries `
    -AllowStartIfOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 30) `
    -MultipleInstances IgnoreNew

foreach ($item in $Schedule) {
    $Action = New-ScheduledTaskAction `
        -Execute "powershell.exe" `
        -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$RunnerScript`"" `
        -WorkingDirectory $ProjectRoot
    $Trigger = New-ScheduledTaskTrigger -Daily -At $item.Time
    Register-ScheduledTask `
        -TaskName $item.Name `
        -Action $Action `
        -Trigger $Trigger `
        -Settings $Settings `
        -Description "Fact-checked AI News Agent ($($item.Time))" `
        -Force | Out-Null
    Write-Host "Registered $($item.Name) at $($item.Time) daily (StartWhenAvailable enabled)."
}

Write-Host ""
Write-Host "Reminder: Make sure GitHub Actions scheduling is disabled so both do not share your daily quota."
