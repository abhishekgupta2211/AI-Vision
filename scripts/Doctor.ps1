<#
aiv doctor: verifies the installed toolchain against the owner-approved locks without any network access.
  - cached archives: size + SHA-256 equal scripts\toolchain.lock.json
  - tool versions: uv 0.13.10, Python 3.13.18, PostgreSQL 18.7, MediaMTX 1.21.4, FFmpeg n9.0.2-39 (LGPL), Caddy 2.11.9, model hash
  - Python venv: installed set equals the 31 pinned wheels exactly
  - npm (if installed): .local\spikes\web tree equals the 50 approved packages
  - guard: RAM and disk
-Strict: exit 1 on any failure (warnings for parts not yet installed count as failures).
Writes docs\evidence\doctor\doctor-<utc>.json
#>
param([switch]$Strict)
$ErrorActionPreference = 'Continue'   # native tools write progress to stderr; results are checked explicitly
. (Join-Path $PSScriptRoot 'AivEnv.ps1')
. (Join-Path $PSScriptRoot 'Heavy.ps1')
Initialize-AivEnvironment
$root = Get-AivRoot; $tools = Join-Path $root '.tools'
$rows = New-Object System.Collections.ArrayList
function Add-Row([string]$Check, [string]$State, [string]$Detail) { [void]$rows.Add([pscustomobject]@{ check = $Check; state = $State; detail = $Detail }); Write-Output ("[{0,-4}] {1}: {2}" -f $State, $Check, $Detail) }
function FirstLine([string]$exe, [string[]]$a) { if (-not (Test-Path $exe)) { return $null }; try { return (((& $exe @a 2>&1) | Out-String).Trim() -split "`r?`n")[0] } catch { return "ERROR $($_.Exception.Message)" } }

$tl = Get-Content (Join-Path $root 'scripts\toolchain.lock.json') -Raw | ConvertFrom-Json
foreach ($t in $tl.tools) {
    $f = Join-Path $tools ("cache\" + $t.file)
    if (-not (Test-Path $f)) { Add-Row "$($t.id) archive" 'MISS' "$($t.file) not in .tools\cache"; continue }
    $ok = ((Get-Item $f).Length -eq [int64]$t.size) -and ((Get-FileHash -Algorithm SHA256 $f).Hash.ToLower() -eq $t.sha256)
    Add-Row "$($t.id) archive hash" $(if ($ok) { 'OK' } else { 'FAIL' }) "$($t.file)"
}
$checks = @(
    @{ id = 'uv'; exe = 'uv-0.13.10\uv.exe'; a = @('--version'); re = '^uv 0\.13\.10' },
    @{ id = 'python'; exe = 'cpython-3.13.18\python\python.exe'; a = @('--version'); re = '^Python 3\.13\.18' },
    @{ id = 'postgres'; exe = 'postgresql-18.7.0\bin\postgres.exe'; a = @('--version'); re = '18\.7' },
    @{ id = 'mediamtx'; exe = 'mediamtx-1.21.4\mediamtx.exe'; a = @('--version'); re = '1\.21\.4' },
    @{ id = 'ffmpeg'; exe = 'ffmpeg-n9.0.2-39-lgpl-shared\bin\ffmpeg.exe'; a = @('-hide_banner', '-version'); re = 'n9\.0\.2-39-g7adfbe40dc' },
    @{ id = 'caddy'; exe = 'caddy-2.11.9\caddy.exe'; a = @('version'); re = 'v2\.11\.9' }
)
foreach ($c in $checks) {
    $v = FirstLine (Join-Path $tools $c.exe) $c.a
    if ($null -eq $v) { Add-Row "$($c.id) version" 'MISS' 'not installed' } else { Add-Row "$($c.id) version" $(if ($v -match $c.re) { 'OK' } else { 'FAIL' }) $v }
}
$ffexe = Join-Path $tools 'ffmpeg-n9.0.2-39-lgpl-shared\bin\ffmpeg.exe'
if (Test-Path $ffexe) { $cfg = (& $ffexe -hide_banner -version 2>&1 | Out-String); Add-Row 'ffmpeg is LGPL (no --enable-gpl)' $(if ($cfg -notmatch '--enable-gpl') { 'OK' } else { 'FAIL' }) 'configuration checked' }
$model = Join-Path $tools 'models\yolox_tiny-0.1.1rc0\yolox_tiny.onnx'
if (Test-Path $model) { $h = (Get-FileHash -Algorithm SHA256 $model).Hash.ToLower(); Add-Row 'model hash' $(if ($h -eq '427cc366d34e27ff7a03e2899b5e3671425c262ea2291f88bb942bc1cc70b0f7') { 'OK' } else { 'FAIL' }) $h } else { Add-Row 'model' 'MISS' 'not installed' }

$uv = Join-Path $tools 'uv-0.13.10\uv.exe'; $vpy = Join-Path $root '.local\.venv\Scripts\python.exe'
if ((Test-Path $uv) -and (Test-Path $vpy)) {
    $have = @(& $uv pip freeze --python $vpy 2>$null | Where-Object { $_ -match '==' } | ForEach-Object { ($_ -replace '_', '-').ToLower() } | Sort-Object)
    $want = @([regex]::Matches((Get-Content (Join-Path $root 'scripts\locks\phase0-python.lock.txt') -Raw), '(?m)^([A-Za-z0-9_.\-]+)==(\S+) \\') | ForEach-Object { ("{0}=={1}" -f $_.Groups[1].Value, $_.Groups[2].Value).Replace('_', '-').ToLower() } | Sort-Object)
    $diff = @(Compare-Object $have $want)
    Add-Row 'python venv equals lock (31)' $(if ($diff.Count -eq 0 -and $have.Count -eq 31) { 'OK' } else { 'FAIL' }) "$($have.Count) installed; differences $($diff.Count)"
} else { Add-Row 'python venv' 'MISS' 'not installed' }

$web = Join-Path $root '.local\spikes\web\node_modules\.pnpm'
if (Test-Path $web) {
    $exp = Get-Content (Join-Path $root 'scripts\locks\phase0-npm-expected.json') -Raw | ConvertFrom-Json
    $want = @($exp.packages | ForEach-Object { "$($_.name)@$($_.version)" } | Sort-Object)
    $dirs = @(Get-ChildItem $web -Directory | Where-Object { $_.Name -ne 'node_modules' -and $_.Name -notlike '.*' } | ForEach-Object { $n = ($_.Name -split '_')[0]; $i = $n.LastIndexOf('@'); ($n.Substring(0, $i) -replace '\+', '/') + '@' + $n.Substring($i + 1) } | Sort-Object -Unique)
    $diff = @(Compare-Object $dirs $want)
    Add-Row 'npm tree equals approved 50' $(if ($diff.Count -eq 0) { 'OK' } else { 'FAIL' }) "$($dirs.Count) installed; differences $($diff.Count)"
} else { Add-Row 'npm tree' 'MISS' 'not installed yet' }

$g = Test-AivGuard -Kind heavy
Add-Row 'guard (RAM, disk)' $(if ($g.Ok) { 'OK' } else { 'FAIL' }) ("available {0} MB, commit {1} %, D: free {2} GiB" -f $g.AvailableMB, $g.CommitPct, $g.DiskFreeGiB)
$bad = @($rows | Where-Object { $_.state -eq 'FAIL' -or ($Strict -and $_.state -eq 'MISS') }).Count
$doc = [ordered]@{ tool = 'doctor'; strict = [bool]$Strict; ran_utc = (Get-Date).ToUniversalTime().ToString('o'); commit = (git -C $root rev-parse --short HEAD); ok = ($bad -eq 0); rows = $rows }
$out = Join-Path $root ("docs\evidence\doctor\doctor-{0}.json" -f (Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssZ'))
New-Item -ItemType Directory -Force -Path (Split-Path $out) | Out-Null
$doc | ConvertTo-Json -Depth 4 | Set-Content -Encoding utf8 $out
Write-Output ("doctor: {0} checks, {1} failing -> {2}" -f $rows.Count, $bad, $out)
if ($bad) { exit 1 } else { exit 0 }
