param(
    [string]$CodexHome, [string]$CodexBin, [string]$PythonPath,
    [string]$Project, [switch]$NonInteractive
)
& (Join-Path $PSScriptRoot 'scripts/forward.ps1') -Command doctor -Options $PSBoundParameters
exit $LASTEXITCODE
