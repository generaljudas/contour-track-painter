# Start the operator's Wizard service in this terminal. The key is entered
# outside Contour, and is supplied to the Node process through its environment.
param(
    [ValidateSet('Private','Local','Public')][string]$Mode = 'Private',
    [ValidateRange(1,10000)][int]$BudgetCents = 10000,
    [switch]$RememberKey,
    [switch]$ForgetKey
)
$ErrorActionPreference = 'Stop'
# Only the staged Windows sponsor can read this cache. A development checkout
# or private publisher never silently loads a sponsor credential.
$hostRoot = Split-Path -Parent $PSScriptRoot
$staged = $hostRoot -eq (Join-Path $env:LOCALAPPDATA 'ContourWizardHost')
$keyPath = Join-Path $hostRoot '.local\openai.dpapi'
if ($ForgetKey) {
    if (!$staged) { throw 'Run this from the installed Wizard host.' }
    if (Test-Path -LiteralPath $keyPath -PathType Leaf) { Remove-Item -LiteralPath $keyPath }
    Write-Host 'Saved Wizard key removed. Restart the host to end its current session.'
    return
}
if ($RememberKey -and (!$staged -or $Mode -eq 'Private')) {
    throw 'Key storage requires the installed Windows sponsor launcher.'
}
$secretNames = [System.Collections.Generic.List[string]]::new()
function Read-WizardSecret([string]$variable, [string]$prompt) {
    if ([Environment]::GetEnvironmentVariable($variable, 'Process')) { return }
    $canReuse = $staged -and $Mode -ne 'Private' -and $variable -eq 'OPENAI_API_KEY'
    $saved = $canReuse -and (Test-Path -LiteralPath $keyPath -PathType Leaf)
    if ($saved -or ($canReuse -and $RememberKey)) {
        # A desktop launcher can pass a newer PowerShell's module paths into
        # Windows PowerShell. Load this engine's module before asking for a key.
        $security = Join-Path $PSHOME 'Modules\Microsoft.PowerShell.Security\Microsoft.PowerShell.Security.psd1'
        Import-Module -Name $security -Scope Local -ErrorAction Stop
    }
    $pointer = [IntPtr]::Zero
    $secure = $null
    try {
        if ($saved) {
            try {
                $secure = Microsoft.PowerShell.Security\ConvertTo-SecureString -String ([IO.File]::ReadAllText($keyPath)) -ErrorAction Stop
            } catch {
                throw 'Cannot open the saved key. Use the original Windows account or run Forget Wizard Key.cmd and start again.'
            }
            Write-Host 'Using the Wizard key saved for this Windows account.'
        } else {
            if ($canReuse -and $RememberKey) {
                Write-Host 'Windows will encrypt this key for future launches under this account.'
            }
            $secure = Read-Host $prompt -AsSecureString
        }
        if (!$secure.Length) { throw 'A key is required.' }
        if ($canReuse -and $RememberKey -and !$saved) {
            [void][IO.Directory]::CreateDirectory((Split-Path -Parent $keyPath))
            $temp = $keyPath + '.' + [Guid]::NewGuid().ToString('N')
            try {
                [IO.File]::WriteAllText($temp, (Microsoft.PowerShell.Security\ConvertFrom-SecureString -SecureString $secure))
                [IO.File]::Move($temp, $keyPath)
            } finally {
                if (Test-Path -LiteralPath $temp -PathType Leaf) { Remove-Item -LiteralPath $temp }
            }
        }
        $pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
        [Environment]::SetEnvironmentVariable($variable,
            [Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer), 'Process')
        $secretNames.Add($variable)
    } finally {
        if ($pointer -ne [IntPtr]::Zero) { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer) }
        if ($secure) { $secure.Dispose() }
    }
}
try {
    $node = Join-Path $PSScriptRoot '..\bin\node.exe'
    if (!(Test-Path -LiteralPath $node)) { $node = (Get-Command node -CommandType Application | Select-Object -First 1).Source }
    if ($Mode -ne 'Private') {
        Write-Host "Contour Wizard - $Mode mode. Budget $BudgetCents cents in estimated reservations."
        Write-Host 'Keep this window open while hosting. Press Ctrl+C to stop.'
    }
    Read-WizardSecret 'OPENAI_API_KEY' 'OpenAI project API key (hidden)'
    if ($Mode -eq 'Private' -and $env:HELPER_PUBLISH -eq 'drafts') {
        Read-WizardSecret 'HELPER_GITHUB_TOKEN' 'GitHub publisher token (hidden)'
    }
    if ($Mode -eq 'Private') {
        & $node (Join-Path $PSScriptRoot 'server.mjs')
    } else {
        $env:HELPER_BUDGET_CENTS = "$BudgetCents"
        & $node (Join-Path $PSScriptRoot 'sponsored.mjs') ('--' + $Mode.ToLowerInvariant())
    }
    if ($LASTEXITCODE -ne 0) { throw 'Wizard service stopped with an error.' }
} finally {
    foreach ($variable in $secretNames) {
        [Environment]::SetEnvironmentVariable($variable, $null, 'Process')
    }
}
