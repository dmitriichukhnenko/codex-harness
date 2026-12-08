param(
    [string]$CodexHome, [string]$CodexBin, [string]$PythonPath,
    [switch]$DryRun, [switch]$NonInteractive
)
& (Join-Path $PSScriptRoot 'scripts/forward.ps1') -Command rollback -Options $PSBoundParameters
exit $LASTEXITCODE
