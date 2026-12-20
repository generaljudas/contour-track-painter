# Exercise the real launch script with a disposable Windows profile path,
# a synthetic key and a stand-in for the Node host. No network requests.
$ErrorActionPreference = 'Stop'
$fixture = Join-Path $env:TEMP ('wizard-key-' + [guid]::NewGuid().ToString('N'))
$root = Join-Path $fixture 'ContourWizardHost'
$tool = Join-Path $root 'helper\StartHost.ps1'
$mock = Join-Path $root 'helper\sponsored.mjs'
$blob = Join-Path $root '.local\openai.dpapi'
$oldProfile = $env:LOCALAPPDATA
$oldKey = $env:OPENAI_API_KEY
try {
    $env:LOCALAPPDATA = $fixture
    $env:OPENAI_API_KEY = $null
    [void][IO.Directory]::CreateDirectory((Split-Path -Parent $tool))
    Copy-Item -LiteralPath "$PSScriptRoot\..\helper\StartHost.ps1" -Destination $tool
    $fake = [guid]::NewGuid().ToString('N')
    $state = @{ prompts=0 }
    function Read-Host {
        $state.prompts++
        # Do not preload the security module before the launcher under test.
        $secure = New-Object Security.SecureString
        foreach ($ch in $fake.ToCharArray()) { $secure.AppendChar($ch) }
        return $secure
    }
    Set-Content -LiteralPath $mock -Encoding Ascii -Value "if(process.env.OPENAI_API_KEY!=='$fake')process.exit(1);"

    & $tool -Mode Local
    if ((Test-Path -LiteralPath $blob) -or $env:OPENAI_API_KEY) { throw 'Unexpected storage.' }
    & $tool -Mode Public -RememberKey
    $ciphertext = [IO.File]::ReadAllText($blob)
    if (!$ciphertext -or $ciphertext.Contains($fake)) { throw 'Invalid encrypted cache.' }
    & $tool -Mode Local
    & $tool -Mode Public -RememberKey
    if ($state.prompts -ne 2 -or $env:OPENAI_API_KEY) { throw 'Repeated prompt or environment leak.' }
    [IO.File]::WriteAllText($blob,'broken')
    try { & $tool -Mode Local; throw 'Accepted a corrupt key.' }
    catch { if ($_.Exception.Message -notlike 'Cannot open the saved key*') { throw } }
    & $tool -ForgetKey
    if (Test-Path -LiteralPath $blob) { throw 'Key was not forgotten.' }
    Write-Host 'Wizard key storage, reuse, session cleanup, corrupt cache and removal passed.'
} finally {
    $env:LOCALAPPDATA = $oldProfile
    $env:OPENAI_API_KEY = $oldKey
    foreach ($file in @($blob,$tool,$mock)) {
        if (Test-Path -LiteralPath $file -PathType Leaf) { Remove-Item -LiteralPath $file }
    }
    foreach ($dir in @("$root\.local","$root\helper",$root,$fixture)) {
        if ([IO.Directory]::Exists($dir)) { [IO.Directory]::Delete($dir) }
    }
}
