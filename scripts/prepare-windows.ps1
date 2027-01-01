# First setup only. All downloads take place before starting the app.
[CmdletBinding()]
param(
    [string] $Cache,
    [string] $QwenFile,
    [switch] $Offline
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$python = Join-Path $root 'runtime\python\python.exe'
$site = Join-Path $root 'apps\web\out\index.html'
$weight = Join-Path $root 'runtime\qwen\Qwen3-0.6B-Q8_0.gguf'
$hash = '9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031'
if ($Cache) { $Cache = [IO.Path]::GetFullPath($Cache) }
if ($QwenFile) { $QwenFile = (Resolve-Path -LiteralPath $QwenFile).Path }
if (-not [Environment]::Is64BitOperatingSystem) { throw 'Use Windows x64.' }
if (-not (Test-Path -LiteralPath $python) -and -not (Get-Command uv.exe -ErrorAction SilentlyContinue)) {
    throw 'Install uv for Windows from https://docs.astral.sh/uv/getting-started/installation/ and reopen your terminal.'
}
if (-not (Test-Path -LiteralPath $site) -and -not (Get-Command npm.cmd -ErrorAction SilentlyContinue)) {
    throw 'The source checkout needs Node.js 20.11 or later with npm. The GitHub Windows preview includes a built site.'
}
function Test-Weight([string]$Path) {
    return ((Get-Item -LiteralPath $Path).Length -eq 639446688 -and
            (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash -eq $hash)
}
if (Test-Path -LiteralPath $weight) {
    if (-not (Test-Weight $weight)) { throw 'The existing Qwen file has an unexpected digest. Inspect it before retrying.' }
} else {
    if ($Offline -and -not $QwenFile) { throw 'Offline mode needs -QwenFile or the verified GGUF under runtime\qwen.' }
    $part = $weight + '.partial-' + [Guid]::NewGuid().ToString('N')
    if ($QwenFile) {
        Copy-Item -LiteralPath $QwenFile -Destination $part
    } else {
        Write-Host 'Fetching Qwen3 0.6B Q8_0 (639 MB) from the official model repository...'
        Invoke-WebRequest -UseBasicParsing -Uri 'https://huggingface.co/Qwen/Qwen3-0.6B-GGUF/resolve/main/Qwen3-0.6B-Q8_0.gguf' -OutFile $part -TimeoutSec 3600
    }
    if (-not (Test-Weight $part)) { throw "Model digest mismatch. The untrusted file was not activated: $part" }
    [IO.File]::Move($part, $weight)
}
if (-not (Test-Path -LiteralPath $python)) {
    $target = Join-Path $root 'runtime\python'
    if (Test-Path -LiteralPath $target) { throw 'An incomplete runtime\python exists. Use a fresh checkout.' }
    $stage = Join-Path $root ('runtime\p-' + [Guid]::NewGuid().ToString('N').Substring(0,10))
    & (Join-Path $root 'tools\portable\rebuild.ps1') -Cache $Cache -Output $stage -Offline:$Offline
    [IO.Directory]::Move($stage,$target)
}
if (-not (Test-Path -LiteralPath $site)) {
    Push-Location -LiteralPath $root
    try {
        $env:NEXT_TELEMETRY_DISABLED='1'
        $opts = @('ci','--no-fund','--no-audit')
        if ($Offline) { $opts += '--offline' }
        & npm.cmd @opts
        if ($LASTEXITCODE) { throw 'npm ci failed.' }
        & npm.cmd run typecheck
        if ($LASTEXITCODE) { throw 'TypeScript check failed.' }
        & npm.cmd run build
        if ($LASTEXITCODE) { throw 'Static export failed.' }
    } finally { Pop-Location }
}
foreach ($needed in @('ALTER EGO.exe','apps\web\out\index.html','apps\web\out\phone\index.html','apps\web\out\view\index.html')) {
    if (-not (Test-Path -LiteralPath (Join-Path $root $needed) -PathType Leaf)) { throw "Missing $needed" }
}
& $python -B -X utf8 (Join-Path $root 'tools\portable\verify.py')
if ($LASTEXITCODE) { throw 'Runtime check failed.' }
Write-Host 'Ready. Open ALTER EGO.exe in the application directory.'
