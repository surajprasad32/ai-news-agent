<#
.SYNOPSIS
    Removes the optional Windows Task Scheduler entries for AI News Agent.
#>
[CmdletBinding()]
param()

$TaskNames = @(
    "AI-News-Agent-Morning",
    "AI-News-Agent-Afternoon",
    "AI-News-Agent-Evening"
)

foreach ($name in $TaskNames) {
    $existing = Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
    if ($existing) {
        Unregister-ScheduledTask -TaskName $name -Confirm:$false
        Write-Host "Removed scheduled task: $name"
    } else {
        Write-Host "Task not found (skipped): $name"
    }
}

$RunnerScript = Join-Path $PSScriptRoot "run_with_notification.ps1"
if (Test-Path $RunnerScript) {
    Remove-Item -Path $RunnerScript -Force
    Write-Host "Removed helper script: $RunnerScript"
}
