param(
    [Parameter(Mandatory)][string]$Command,
    [Parameter(Mandatory)][System.Collections.IDictionary]$Options
)

$arguments = @((Join-Path $PSScriptRoot 'harness.py'), $Command)
foreach ($key in $Options.Keys) {
    if ($key -eq 'PythonPath') { continue }
    $flag = '--' + ($key -creplace '([a-z])([A-Z])', '$1-$2').ToLowerInvariant()
    $value = $Options[$key]
    if ($value -is [System.Management.Automation.SwitchParameter]) {
        if ($value) { $arguments += $flag }
    } else {
        foreach ($item in $value) { $arguments += @($flag, $item) }
    }
}
& (Join-Path $PSScriptRoot 'run-python.ps1') -PythonPath $Options['PythonPath'] -Arguments $arguments
exit $LASTEXITCODE
