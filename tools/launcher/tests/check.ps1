# Run from the application root with:
#   & .\tools\launcher\tests\check.ps1
# Or specify an EXE from a trusted build:
#   & .\tools\launcher\tests\check.ps1 -Exe '.\ALTER EGO.exe'
# This script never invokes the launcher's Main and never opens a browser.
# It loads the controls by reflection in a test host. Only test trusted files.
param([string]$Exe = (Join-Path $PSScriptRoot '..\..\..\ALTER EGO.exe'))
$ErrorActionPreference='Stop'
$target=Get-Item -LiteralPath $Exe -ErrorAction Stop
if ($target.PSIsContainer -or $target.Extension -ne '.exe') {throw 'Select the ALTER EGO launcher EXE'}
$source=Join-Path $PSScriptRoot 'PaintCheck.cs'
$Variant='candidate'
$sha=(Get-FileHash -LiteralPath $target.FullName).Hash
if ($sha -eq '40E38C7E24DC52E1C32E62BEAB766612B97FD024EC771F9EE552967F87155226') { $Variant='original' }
$temp=Join-Path $PSScriptRoot ('.check\paint-'+[guid]::NewGuid().ToString('N'))
$null=New-Item -ItemType Directory -Path $temp -ErrorAction Stop
Write-Output "Tests and log in $temp"
Push-Location -LiteralPath $temp
try {
    $binary="$Variant.exe"
    Copy-Item -LiteralPath $target.FullName -Destination $binary
    if ((Get-FileHash -LiteralPath $binary).Hash -ne $sha) {throw 'Test copy changed'}
    $csc="$env:SystemRoot\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
    if (-not (Test-Path -LiteralPath $csc)) { $csc="$env:SystemRoot\Microsoft.NET\Framework\v4.0.30319\csc.exe" }
    & $csc /nologo /noconfig /codepage:65001 /optimize+ /warnaserror+ /platform:anycpu /target:exe /r:System.dll /r:System.Core.dll /r:System.Drawing.dll /r:System.Windows.Forms.dll /out:PaintCheck.exe $source
    if($LASTEXITCODE -ne 0) {throw 'PaintCheck failed to compile'}
    "File version $($target.VersionInfo.FileVersion) SHA256 $sha" | Set-Content -Encoding utf8 -LiteralPath "$Variant.log"
    & .\PaintCheck.exe $binary | Add-Content -Encoding utf8 -LiteralPath "$Variant.log"
    $code=$LASTEXITCODE
    Get-Content -Encoding UTF8 -LiteralPath "$Variant.log"
    exit $code
}finally {
    Pop-Location
}
