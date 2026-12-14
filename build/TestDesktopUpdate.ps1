$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$fixture = Join-Path ([IO.Path]::GetTempPath()) ('ACR-update-test-' + [Guid]::NewGuid().ToString('N'))
[void][IO.Directory]::CreateDirectory($fixture)
try {
    $test = Join-Path $fixture 'TestDesktopUpdate.exe'
    $source = Join-Path $root 'app/DesktopUpdate.cs'
    & $compiler /nologo /target:exe "/out:$test" /r:System.Windows.Forms.dll /r:System.Web.Extensions.dll /r:System.Net.Http.dll /r:System.IO.Compression.dll /r:System.IO.Compression.FileSystem.dll $source (Join-Path $PSScriptRoot 'TestDesktopUpdate.cs')
    if ($LASTEXITCODE -ne 0) { throw 'The updater fixture did not compile.' }
    & $test $fixture
    if ($LASTEXITCODE -ne 0) { throw 'The updater fixture failed.' }
} finally {
    [IO.Directory]::Delete($fixture, $true)
}
