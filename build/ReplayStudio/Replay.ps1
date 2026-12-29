# Forward all arguments to the same isolated interpreter and tools as the desktop.
$ErrorActionPreference = 'Stop'
$config = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'local.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$before = @{}
try {
    foreach ($setting in $config.PSObject.Properties) {
        if ($setting.Name.StartsWith('CONTOUR_')) {
            $before[$setting.Name] = [Environment]::GetEnvironmentVariable($setting.Name, 'Process')
            [Environment]::SetEnvironmentVariable($setting.Name, $setting.Value, 'Process')
        }
    }
    & $config.python -I -B -u -X utf8 (Join-Path $config.source 'studio.py') @args
    $status = $LASTEXITCODE
} finally {
    foreach ($name in $before.Keys) {
        [Environment]::SetEnvironmentVariable($name, $before[$name], 'Process')
    }
}
exit $status
