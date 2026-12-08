param([string]$PythonPath)

$tests = Join-Path $PSScriptRoot 'tests'
$arguments = @('-m', 'unittest', 'discover', '-s', $tests, '-v')
& (Join-Path $PSScriptRoot 'scripts/run-python.ps1') -PythonPath $PythonPath -Arguments $arguments
exit $LASTEXITCODE
