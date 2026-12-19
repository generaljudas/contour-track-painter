# Start the operator's Wizard service in this terminal. The key is entered
# outside Contour, and is supplied to the Node process through its environment.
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
    Read-WizardSecret 'OPENAI_API_KEY' 'OpenAI project API key (hidden)'
    if ($env:HELPER_PUBLISH -eq 'drafts') {
        Read-WizardSecret 'HELPER_GITHUB_TOKEN' 'GitHub publisher token (hidden)'
    }
    $node = (Get-Command node -CommandType Application | Select-Object -First 1).Source
    & $node (Join-Path $PSScriptRoot 'server.mjs')
    if ($LASTEXITCODE -ne 0) { throw 'Wizard service stopped with an error.' }
} finally {
    foreach ($variable in $secretNames) {
        [Environment]::SetEnvironmentVariable($variable, $null, 'Process')
    }
}
