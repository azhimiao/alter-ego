# Developer tool only. Runtime startup never runs this script or downloads anything.
[CmdletBinding()]
param(
    [string] $Output,
    [string] $Cache,
    [switch] $Offline
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..')).Path
if (-not $Output) { $Output = Join-Path $root 'runtime\python' }
$Output = [IO.Path]::GetFullPath($Output)
if (Test-Path -LiteralPath $Output) {
    throw 'Choose a fresh -Output directory. This tool never replaces the running application.'
}
$uv = (Get-Command uv -CommandType Application | Select-Object -First 1).Source
$tar = (Get-Command tar.exe -CommandType Application | Select-Object -First 1).Source
$buildRoot = Join-Path ([IO.Path]::GetTempPath()) ('ae-' + [Guid]::NewGuid().ToString('N').Substring(0,12))
# Long temporary paths can exceed MAX_PATH when unpacking ONNX Runtime.
if ($buildRoot.Length -gt 136 -or $Output.Length -gt 138) {
    throw 'Use a shorter application or TEMP path before rebuilding the runtime.'
}
New-Item -ItemType Directory -Path $buildRoot | Out-Null
if (-not $Cache) { $Cache = $buildRoot }
if (-not (Test-Path -LiteralPath $Cache -PathType Container)) {
    New-Item -ItemType Directory -Path $Cache | Out-Null
}
$Cache = (Resolve-Path -LiteralPath $Cache).Path
Write-Host "Build workspace $buildRoot"

function Get-VerifiedArtifact {
    param([string] $Name, [string] $URL, [string] $SHA256)
    $file = Join-Path $Cache $Name
    if (-not (Test-Path -LiteralPath $file -PathType Leaf)) {
        if ($Offline) { throw "Missing cached artifact $Name" }
        Write-Host "Fetching $Name"
        Invoke-WebRequest -UseBasicParsing -Uri $URL -OutFile $file -TimeoutSec 180
    }
    if ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -ne $SHA256) {
        throw "Unexpected digest for $Name"
    }
    return $file
}

$pythonName = 'cpython-3.11.15+20260728-x86_64-pc-windows-msvc-install_only_stripped.tar.gz'
$archive = Get-VerifiedArtifact $pythonName 'https://github.com/astral-sh/python-build-standalone/releases/download/20260728/cpython-3.11.15%2B20260728-x86_64-pc-windows-msvc-install_only_stripped.tar.gz' '64a804111830c5329bfc5a4d95d6cbcbb377caa2c02195101edf85d15fc53099'
$llamaName = 'llama_cpp_python-0.3.19-cp311-cp311-win_amd64.whl'
$llamaURL = "https://github.com/abetlen/llama-cpp-python/releases/download/v0.3.19/$llamaName"
$llama = Get-VerifiedArtifact $llamaName $llamaURL '6ac5093812742a5b7c6836a7507404be6c143b60aa1281644039256abbbfd12a'
$msvcName = 'msvc_runtime-14.44.35112-cp311-cp311-win_amd64.whl'
$msvcURL = "https://files.pythonhosted.org/packages/ce/92/5a10262c2a489d5854f96d69e287923d6f720c4935dd26634deb7a5426e9/$msvcName"
$msvc = Get-VerifiedArtifact $msvcName $msvcURL 'aba7fbe71897d25ed53fbb7f391e9f50289378a8a9ae218ba18530c663448391'

& $tar -xf $archive -C $buildRoot
if ($LASTEXITCODE -ne 0) { throw 'Could not unpack the verified CPython archive.' }
$base = Join-Path $buildRoot 'python\python.exe'
$envDir = Join-Path $buildRoot 'venv'
$interpreter = Join-Path $envDir 'Scripts\python.exe'
& $uv venv --offline --python $base $envDir
if ($LASTEXITCODE -ne 0) { throw 'Virtual environment creation failed.' }
$inputLock = [IO.File]::ReadAllText((Join-Path $root 'apps\api\requirements.lock'))
$localLock = Join-Path $buildRoot 'windows.lock'
[IO.File]::WriteAllText($localLock, $inputLock.Replace($llamaURL, ([Uri]$llama).AbsoluteUri))
$flags = @()
if ($Offline) { $flags += '--offline' }
& $uv pip sync @flags --only-binary ':all:' --python $interpreter $localLock
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
& $uv pip check --offline --python $interpreter
if ($LASTEXITCODE -ne 0) { throw 'Dependency check failed.' }
& $interpreter -I -B -X utf8 (Join-Path $PSScriptRoot 'build.py') --llama-wheel $llama --msvc-wheel $msvc --output $Output
if ($LASTEXITCODE -ne 0) { throw 'Runtime build failed.' }
$manifest = Join-Path $Output 'SHA256SUMS.txt'
$expected = '7cb71c7b8845341f7b0f6f1f22e193f0a5fe5d3f61291f25ea6db61c84efcacf'
if ((Get-FileHash -LiteralPath $manifest -Algorithm SHA256).Hash -ne $expected) {
    throw 'The rebuilt file list differs from this release. Review it before use.'
}
Write-Host 'Rebuild matched the Windows x64 release manifest.'
