param(
    [string]$PythonPath,
    [Parameter(Mandatory)][string[]]$Arguments
)

$ErrorActionPreference = 'Stop'
$runtime = $PythonPath
$prefix = @()
if (!$runtime) { $runtime = $env:CODEX_HARNESS_PYTHON }
if (!$runtime) {
    foreach ($name in 'python3', 'python') {
        $command = Get-Command $name -CommandType Application -ErrorAction SilentlyContinue |
            Where-Object { $_.Source -notmatch '[/\\]Microsoft[/\\]WindowsApps[/\\]' } |
            Select-Object -First 1
        if ($command) { $runtime = $command.Source; break }
    }
}
if (!$runtime) {
    $launcher = Get-Command py -CommandType Application -ErrorAction SilentlyContinue
    if ($launcher) { $runtime = $launcher.Source; $prefix = @('-3') }
}
if (!$runtime) { throw 'Python 3.11+ is required. Put it on PATH or specify -PythonPath.' }

$previousEncoding = [Console]::OutputEncoding
try {
    [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
    & $runtime @prefix @Arguments
    $result = $LASTEXITCODE
} finally {
    [Console]::OutputEncoding = $previousEncoding
}
exit $result
