# Start the operator's Wizard service in this terminal. The key is entered
# outside Contour, and is supplied to the Node process through its environment.
param(
    [ValidateSet('Private','Local','Public')][string]$Mode = 'Private',
    [ValidateRange(1,10000)][int]$BudgetCents = 10000
)
$ErrorActionPreference = 'Stop'
$secretNames = [System.Collections.Generic.List[string]]::new()
function Read-WizardSecret([string]$variable, [string]$prompt) {
    if ([Environment]::GetEnvironmentVariable($variable, 'Process')) { return }
    $secure = Read-Host $prompt -AsSecureString
    if (!$secure.Length) { throw 'A key is required.' }
    $pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
    try {
        [Environment]::SetEnvironmentVariable($variable,
            [Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer), 'Process')
        $secretNames.Add($variable)
    } finally {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer)
        $secure.Dispose()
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
