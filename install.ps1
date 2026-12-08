param(
    [string]$CodexHome, [string]$CodexBin, [string]$PythonPath, [string]$Profile,
    [string[]]$Enable, [string[]]$Disable, [string]$ModelInstructions,
    [switch]$DryRun, [switch]$NonInteractive
)
& (Join-Path $PSScriptRoot 'scripts/forward.ps1') -Command install -Options $PSBoundParameters
exit $LASTEXITCODE
