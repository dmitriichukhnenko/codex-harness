param(
    [string]$PythonPath, [string]$Profile,
    [string[]]$Enable, [string[]]$Disable, [string]$ModelInstructions,
    [switch]$DryRun
)
& (Join-Path $PSScriptRoot 'scripts/forward.ps1') -Command build -Options $PSBoundParameters
exit $LASTEXITCODE
