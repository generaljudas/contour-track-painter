param(
    [Parameter(Mandatory=$true)][string]$WebView2Sdk,
    [Parameter(Mandatory=$true)][string]$OutputDirectory,
    [switch]$WorkshopStudio
)
$ErrorActionPreference = 'Stop'
$appSource = Join-Path (Split-Path -Parent $PSScriptRoot) 'app'
$studioEngine = Join-Path (Split-Path -Parent $PSScriptRoot) '.local\studio_engine.js'
if ($WorkshopStudio -and !(Test-Path -LiteralPath $studioEngine -PathType Leaf)) {
    throw 'Build community/studio first.'
}
$sdk = [IO.Path]::GetFullPath($WebView2Sdk)
$output = [IO.Path]::GetFullPath($OutputDirectory)
if ([IO.Directory]::Exists($output)) { throw 'Choose a new output directory; existing files are never replaced.' }
$references = @(
    (Join-Path $sdk 'lib\net462\Microsoft.Web.WebView2.Core.dll'),
    (Join-Path $sdk 'lib\net462\Microsoft.Web.WebView2.WinForms.dll'),
    (Join-Path $sdk 'runtimes\win-x64\native\WebView2Loader.dll')
)
foreach ($path in $references) {
    if (![IO.File]::Exists($path)) { throw "Missing prepared WebView2 SDK file: $path" }
}
$compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (![IO.File]::Exists($compiler)) { throw 'The Windows .NET Framework C# compiler is missing.' }
[void][IO.Directory]::CreateDirectory($output)
foreach ($path in $references) { Copy-Item -LiteralPath $path -Destination $output }
$update = Join-Path $appSource 'DesktopUpdate.cs'
$updateReferences = @('/r:System.Windows.Forms.dll','/r:System.Web.Extensions.dll','/r:System.Net.Http.dll',
    '/r:System.IO.Compression.dll','/r:System.IO.Compression.FileSystem.dll')
& $compiler /nologo /target:winexe /platform:x64 /define:UPDATE_WORKER "/out:$output\AppUpdater.exe" @updateReferences $update
if ($LASTEXITCODE -ne 0) { throw 'Desktop updater compilation failed.' }
& $compiler /nologo /target:winexe /platform:x64 "/win32icon:$appSource\Contour.ico" "/out:$output\Contour.exe" @updateReferences /r:System.Drawing.dll "/r:$($references[0])" "/r:$($references[1])" (Join-Path $appSource 'NativeHost.cs') $update
if ($LASTEXITCODE -ne 0) { throw 'Native host compilation failed.' }
Get-ChildItem -LiteralPath $appSource -File | Where-Object { $_.Extension -in '.py','.md','.cmd','.txt' } | ForEach-Object {
    Copy-Item -LiteralPath $_.FullName -Destination $output
}
Copy-Item -LiteralPath (Join-Path $appSource 'ui') -Destination $output -Recurse
if ($WorkshopStudio) { Copy-Item -LiteralPath $studioEngine -Destination (Join-Path $output 'ui') }
Write-Output "Compiled host and copied source to $output. External worker/Stage Lab dependencies are still required."
