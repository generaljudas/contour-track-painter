# Stage only the helper and its pinned runtime, outside the synced workspace.
param([Parameter(Mandatory=$true)][string]$NodeRuntime, [switch]$RememberKey)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$dest = Join-Path $env:LOCALAPPDATA 'ContourWizardHost'
if (!(Test-Path -LiteralPath (Join-Path $PSScriptRoot 'runtime\node_modules\quickjs-emscripten-core'))) {
    throw 'Install the pinned runtime first.'
}
if ((& (Join-Path $NodeRuntime 'node.exe') --version) -notmatch '^v24\.') { throw 'Provide Node 24 and its LICENSE.txt.' }
foreach ($dir in @('bin','helper','app\ui','helper\runtime')) {
    [void][IO.Directory]::CreateDirectory((Join-Path $dest $dir))
}
& (Join-Path $NodeRuntime 'node.exe') (Join-Path $PSScriptRoot 'build-reference.mjs') (Join-Path $dest 'helper\public-source.json')
if ($LASTEXITCODE) { throw 'Could not freeze the public Wizard reference.' }
foreach ($name in @('node.exe','LICENSE.txt')) {
    Copy-Item -LiteralPath (Join-Path $NodeRuntime $name) -Destination (Join-Path $dest 'bin')
}
foreach ($name in @('StartHost.ps1','admin.mjs','review-editor.mjs','editor.mjs','sponsored.mjs','server.mjs','features.mjs','guardrails.mjs','reference.mjs','scope.mjs','reasoning.mjs','workspace.mjs','codex.mjs','providers.mjs')) {
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot $name) -Destination (Join-Path $dest 'helper')
}
foreach ($name in @('editor_patch.js','index.html','style.css','app.js','map.js','navigation.js','shortcuts.js',
                    'layers_ui.js','road_editor.js','workflow_ui.js','feature_contract.js','wizard_brief.js','helper_model.js','workspace_actions.js','helper_presets.js')) {
    Copy-Item -LiteralPath (Join-Path $root "app\ui\$name") -Destination (Join-Path $dest 'app\ui')
}
foreach ($name in @('verify.mjs','engine.mjs','package.json')) {
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot "runtime\$name") -Destination (Join-Path $dest 'helper\runtime')
}
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'features') -Destination (Join-Path $dest 'helper') -Recurse -Force
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'runtime\node_modules') -Destination (Join-Path $dest 'helper\runtime') -Recurse -Force
$flags = if ($RememberKey) { ' -RememberKey' } else { '' }
foreach ($mode in @('Local','Public')) {
    $line = '@echo off' + [Environment]::NewLine + 'powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File "%~dp0helper\StartHost.ps1" -Mode ' + $mode + $flags + [Environment]::NewLine + 'if errorlevel 1 pause'
    Set-Content -LiteralPath (Join-Path $dest "Start Wizard $mode.cmd") -Value $line -Encoding Ascii
}
$forget = '@echo off' + [Environment]::NewLine + 'powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File "%~dp0helper\StartHost.ps1" -ForgetKey' + [Environment]::NewLine + 'if errorlevel 1 pause'
Set-Content -LiteralPath (Join-Path $dest 'Forget Wizard Key.cmd') -Value $forget -Encoding Ascii
Write-Host "Launchers prepared in $dest. No credentials included."
