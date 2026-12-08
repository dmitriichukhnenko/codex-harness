param(
    [string]$CodexHome, [string]$CodexBin, [string]$PythonPath, [string]$Profile,
    [string[]]$Enable, [string[]]$Disable, [string]$ModelInstructions,
    [switch]$Upstream, [string]$Candidate, [string]$RecordReview,
    [switch]$DryRun, [switch]$NonInteractive
)
& (Join-Path $PSScriptRoot 'scripts/forward.ps1') -Command update -Options $PSBoundParameters
exit $LASTEXITCODE
