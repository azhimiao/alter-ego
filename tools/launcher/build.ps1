# Regenerate the icon and launcher artwork from geometry, then compile the app.
# For a normal rebuild using the included assets, run build.cmd directly.
[CmdletBinding()]
param()
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (-not (Test-Path -LiteralPath $compiler -PathType Leaf)) {
    $compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework\v4.0.30319\csc.exe'
}
if (-not (Test-Path -LiteralPath $compiler -PathType Leaf)) {
    throw 'The .NET Framework C# compiler (csc.exe) could not be found.'
}
$source = (Resolve-Path -LiteralPath $PSScriptRoot).Path
$root = (Resolve-Path -LiteralPath (Join-Path $source '..\..')).Path
$work = Join-Path ([IO.Path]::GetTempPath()) ('AlterEgo-' + [guid]::NewGuid().ToString('N'))
$null = New-Item -ItemType Directory -Path $work
try {
    $options = @('/nologo', '/noconfig', '/codepage:65001', '/optimize+', '/warnaserror+',
                 '/platform:anycpu', '/r:System.dll', '/r:System.Core.dll', '/r:System.Drawing.dll')
    & $compiler @options /target:exe "/out:$work\Rings.exe" "$source\Rings.cs"
    if ($LASTEXITCODE -ne 0) { throw 'Could not compile the icon renderer.' }
    & "$work\Rings.exe" "$work\rings.ico" "$work\Rings.png"
    if ($LASTEXITCODE -ne 0) { throw 'Could not render the icon.' }
    Copy-Item -LiteralPath "$work\rings.ico" -Destination "$source\rings.ico" -Force
    Copy-Item -LiteralPath "$work\Rings.png" -Destination "$source\rings.png" -Force
    & "$source\build.cmd"
    if ($LASTEXITCODE -ne 0) { throw 'Could not compile the launcher.' }
    Write-Output "Built $root\ALTER EGO.exe"
}
finally {
    foreach ($leaf in @('Rings.exe', 'rings.ico', 'Rings.png')) {
        $file = Join-Path $work $leaf
        if (Test-Path -LiteralPath $file -PathType Leaf) { Remove-Item -LiteralPath $file -Force }
    }
    [System.IO.Directory]::Delete($work, $false)
}
