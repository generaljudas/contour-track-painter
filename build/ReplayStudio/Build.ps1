param(
    [Parameter(Mandatory=$true)][string]$Base,
    [Parameter(Mandatory=$true)][string]$OutputDirectory,
    [Parameter(Mandatory=$true)][string]$Python,
    [Parameter(Mandatory=$true)][string]$FFmpeg,
    [Parameter(Mandatory=$true)][string]$Rushes,
    [string]$Media,
    [string]$AcrSound
)
$ErrorActionPreference='Stop'
$base=[IO.Path]::GetFullPath($Base)
$output=[IO.Path]::GetFullPath($OutputDirectory)
if (Test-Path -LiteralPath $output) {throw 'Choose a new output folder.'}
$config=[ordered]@{
    python=(Resolve-Path -LiteralPath $Python).Path
    source=$PSScriptRoot
    CONTOUR_RUSHES=[IO.Path]::GetFullPath($Rushes)
    CONTOUR_FFMPEG=(Resolve-Path -LiteralPath $FFmpeg).Path
}
if ($Media) {$config.CONTOUR_STUDIO_MEDIA=(Resolve-Path -LiteralPath $Media).Path}
if ($AcrSound) {$config.CONTOUR_ACR_SOUND=(Resolve-Path -LiteralPath $AcrSound).Path}
$dependencies=@('Microsoft.Web.WebView2.Core.dll','Microsoft.Web.WebView2.WinForms.dll',
    'WebView2Loader.dll','WebView2-LICENSE.txt','WebView2-NOTICE.txt')
foreach ($name in $dependencies) {
    if (!(Test-Path -LiteralPath (Join-Path $base $name) -PathType Leaf)) {throw "Missing $name from the trusted Contour base."}
}
$icon=Join-Path $PSScriptRoot '..\..\app\Contour.ico'
$compiler=Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
[void][IO.Directory]::CreateDirectory($output)
foreach ($name in $dependencies) {Copy-Item -LiteralPath (Join-Path $base $name) -Destination $output}
foreach ($name in @('desk.html','Replay.ps1','README.md','OPERATOR.md')) {
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot $name) -Destination $output
}
[IO.File]::WriteAllText((Join-Path $output 'local.json'),($config|ConvertTo-Json),[Text.UTF8Encoding]::new($false))
& $compiler /nologo /target:winexe /platform:x64 "/win32icon:$icon" "/out:$output\Contour Replay Studio.exe" /r:System.Windows.Forms.dll /r:System.Web.Extensions.dll /r:System.Drawing.dll "/r:$output\Microsoft.Web.WebView2.Core.dll" "/r:$output\Microsoft.Web.WebView2.WinForms.dll" (Join-Path $PSScriptRoot 'Desk.cs')
if ($LASTEXITCODE -ne 0) {throw 'Replay Studio compilation failed.'}
Write-Output "Built local host in $output. Keep the source checkout and its dependencies in place."
