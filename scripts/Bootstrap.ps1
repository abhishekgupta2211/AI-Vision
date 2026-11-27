<#
Phase 0 bootstrap (owner-approved manifest, commit 7ef947b). Every part re-runs gate 1 (preflight) and gate 2 (live lock
re-verification) first and fails closed.
  scripts\aiv.ps1 bootstrap tools  -Accept   7 tools: size + SHA-256 vs GitHub digest and publisher checksum file, then tar.exe extract
  scripts\aiv.ps1 bootstrap python -Accept   31 wheels: uv pip sync --require-hashes --only-binary :all:, then exact freeze check
  scripts\aiv.ps1 bootstrap npm    -Accept   50 packages: lockfile-only, integrity compare, frozen install --ignore-scripts, tree check
Writes docs\evidence\bootstrap\<part>.json.
#>
param([Parameter(Position = 0, Mandatory)][ValidateSet('tools', 'python', 'npm')][string]$Part, [switch]$Accept)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'AivEnv.ps1')
. (Join-Path $PSScriptRoot 'Heavy.ps1')
Initialize-AivEnvironment
$root = Get-AivRoot
$tools = Join-Path $root '.tools'
$ProgressPreference = 'SilentlyContinue'
if (-not $Accept) { Write-Error 'bootstrap downloads approved items only and requires -Accept'; exit 1 }
$evidence = [ordered]@{ part = $Part; started_utc = (Get-Date).ToUniversalTime().ToString('o'); commit = (git -C $root rev-parse --short HEAD); steps = New-Object System.Collections.ArrayList }
function Step([string]$Name, [bool]$Ok, [string]$Detail) {
    [void]$evidence.steps.Add([pscustomobject]@{ step = $Name; ok = $Ok; detail = $Detail })
    $mark = if ($Ok) { 'OK  ' } else { 'FAIL' }
    Write-Output ("[{0}] {1}: {2}" -f $mark, $Name, $Detail)
}
function Finish([bool]$Ok) {
    $evidence.ended_utc = (Get-Date).ToUniversalTime().ToString('o'); $evidence.ok = $Ok
    $out = Join-Path $root "docs\evidence\bootstrap\$Part.json"
    New-Item -ItemType Directory -Force -Path (Split-Path $out) | Out-Null
    $evidence | ConvertTo-Json -Depth 6 | Set-Content -Encoding utf8 $out
    Write-Output "evidence -> $out"
    if ($Ok) { exit 0 } else { exit 1 }
}

# ---------------- gates 1 and 2
& (Join-Path $PSScriptRoot 'Preflight.ps1') -SnapshotName "pre-$Part"
if ($LASTEXITCODE -ne 0) { Step 'gate 1 preflight' $false 'failed; see evidence'; Finish $false }
Step 'gate 1 preflight' $true 'passed'
& (Join-Path $PSScriptRoot 'VerifyLocks.ps1') -Part $Part
if ($LASTEXITCODE -ne 0) { Step 'gate 2 verify-locks' $false 'failed; see evidence'; Finish $false }
Step 'gate 2 verify-locks' $true "all $Part pins match live metadata; lock files identical to 7ef947b"

if ($Part -eq 'tools') {
    $tl = Get-Content (Join-Path $root 'scripts\toolchain.lock.json') -Raw | ConvertFrom-Json
    $quar = Join-Path $tools '_quarantine'; $cache = Join-Path $tools 'cache'
    New-Item -ItemType Directory -Force -Path $quar, $cache | Out-Null
    $checksumSource = @{
        T1 = @{ url = 'https://github.com/astral-sh/uv/releases/download/0.13.10/uv-x86_64-pc-windows-msvc.zip.sha256'; algo = 'SHA256' }
        T2 = @{ url = 'https://github.com/astral-sh/python-build-standalone/releases/download/20261124/SHA256SUMS'; algo = 'SHA256' }
        T3 = @{ url = 'https://github.com/theseus-rs/postgresql-binaries/releases/download/18.7.0/postgresql-18.7.0-x86_64-pc-windows-msvc.zip.sha256'; algo = 'SHA256' }
        T4 = @{ url = 'https://github.com/bluenviron/mediamtx/releases/download/v1.21.4/checksums.sha256'; algo = 'SHA256' }
        T5 = @{ url = 'https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/download/autobuild-2026-10-31-12-59/checksums.sha256'; algo = 'SHA256' }
        T6 = @{ url = 'https://github.com/caddyserver/caddy/releases/download/v2.11.9/caddy_2.11.9_checksums.txt'; algo = 'SHA512' }
    }
    $curlBase = @('-L', '--fail', '--silent', '--show-error', '--proto', '=https', '--proto-redir', '=https', '--tlsv1.2', '-A', 'aiv-bootstrap')
    foreach ($t in $tl.tools) {
        $file = Join-Path $quar $t.file
        $final = Join-Path $cache $t.file
        if ([uri]$t.url -and ([uri]$t.url).Host -ne 'github.com') { Step "$($t.id) host" $false "URL host is not github.com"; Finish $false }
        # download (or reuse a previously verified cached copy)
        $src = $final
        if (-not (Test-Path $final)) {
            & curl.exe @curlBase -o $file $t.url
            if ($LASTEXITCODE -ne 0) { Step "$($t.id) download" $false "curl exit $LASTEXITCODE"; Finish $false }
            $src = $file
        }
        $size = (Get-Item $src).Length
        if ($size -ne [int64]$t.size) { Remove-Item $src -Force; Step "$($t.id) size" $false "$size != $($t.size); file deleted"; Finish $false }
        $sha = (Get-FileHash -Algorithm SHA256 $src).Hash.ToLower()
        if ($sha -ne $t.sha256) { Remove-Item $src -Force; Step "$($t.id) sha256" $false "$sha != pinned; file deleted"; Finish $false }
        $detail = "size $size and SHA-256 $sha match the pin and the GitHub digest (gate 2)"
        if ($checksumSource.ContainsKey($t.id)) {
            $cs = $checksumSource[$t.id]
            $csFile = Join-Path $quar ("checksum-" + $t.id + ".txt")
            & curl.exe @curlBase -o $csFile $cs.url
            if ($LASTEXITCODE -ne 0) { Step "$($t.id) checksum file" $false "curl exit $LASTEXITCODE"; Finish $false }
            $lines = Get-Content $csFile
            $base = [IO.Path]::GetFileName($t.file)
            $line = @($lines | Where-Object { $_ -match [regex]::Escape($base) -or $lines.Count -eq 1 })[0]
            $expected = ($line -split '\s+')[0].ToLower()
            $actual = if ($cs.algo -eq 'SHA256') { $sha } else { (Get-FileHash -Algorithm SHA512 $src).Hash.ToLower() }
            if ($expected -ne $actual) { Remove-Item $src -Force; Step "$($t.id) publisher checksum" $false "$($cs.algo) mismatch with publisher file; file deleted"; Finish $false }
            $detail += "; publisher $($cs.algo) file agrees"
        } else {
            $detail += '; no publisher checksum exists (pinned hash agreed by 3 independent mirrors)'
        }
        if ($src -ne $final) { Move-Item $src $final -Force }
        Step "$($t.id) verify $($t.file)" $true $detail
    }
    # PostgreSQL signed provenance (public data via the installed GitHub CLI)
    $pgzip = Join-Path $cache 'postgresql-18.7.0-x86_64-pc-windows-msvc.zip'
    $gh = Get-Command gh -ErrorAction SilentlyContinue
    if (-not $gh) { Remove-Item $pgzip -Force; Step 'T3 sigstore attestation' $false 'gh CLI not found; PostgreSQL archive deleted; stopping before extraction'; Finish $false }
    # gh follows XDG_CONFIG_HOME (redirected into .local); point it at the owner's existing sign-in, read-only use
    $env:GH_CONFIG_DIR = Join-Path $env:APPDATA 'GitHub CLI'
    $o = & gh attestation verify $pgzip --repo theseus-rs/postgresql-binaries 2>&1 | Out-String
    $ok = ($LASTEXITCODE -eq 0)
    $flat = ($o.Trim() -replace '\s+', ' ')
    Step 'T3 sigstore attestation (gh attestation verify)' $ok $flat.Substring(0, [Math]::Min(500, $flat.Length))
    if (-not $ok) { Remove-Item $pgzip -Force; Write-Warning 'attestation failed: PostgreSQL archive deleted; stopping before any extraction'; Finish $false }

    # extract into new empty folders
    $slug = @{ T1 = 'uv-0.13.10'; T2 = 'cpython-3.13.18'; T3 = 'postgresql-18.7.0'; T4 = 'mediamtx-1.21.4'; T5 = 'ffmpeg-n9.0.2-39-lgpl-shared'; T6 = 'caddy-2.11.9' }
    foreach ($t in $tl.tools) {
        if ($t.id -eq 'T7') {
            $mdir = Join-Path $tools 'models\yolox_tiny-0.1.1rc0'; New-Item -ItemType Directory -Force -Path $mdir | Out-Null
            Copy-Item (Join-Path $cache $t.file) (Join-Path $mdir $t.file) -Force
            $h = (Get-FileHash -Algorithm SHA256 (Join-Path $mdir $t.file)).Hash.ToLower()
            Step 'T7 install model' ($h -eq $t.sha256) ".tools\models\yolox_tiny-0.1.1rc0\yolox_tiny.onnx sha256 $h"
            continue
        }
        $dest = Join-Path $tools $slug[$t.id]
        if (Test-Path $dest) { Step "$($t.id) extract" $true "already present: $dest"; continue }
        $tmp = "$dest.extracting"
        if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
        New-Item -ItemType Directory -Force -Path $tmp | Out-Null
        & tar.exe -xf (Join-Path $cache $t.file) -C $tmp
        if ($LASTEXITCODE -ne 0) { Step "$($t.id) extract" $false "tar exit $LASTEXITCODE"; Finish $false }
        $items = @(Get-ChildItem $tmp -Force)
        if ($t.id -ne 'T2' -and $items.Count -eq 1 -and $items[0].PSIsContainer) {
            Move-Item $items[0].FullName "$dest.flat"; Remove-Item $tmp -Force; Move-Item "$dest.flat" $dest
        } else { Move-Item $tmp $dest }
        $bytes = (Get-ChildItem $dest -Recurse -File -Force | Measure-Object Length -Sum).Sum
        Step "$($t.id) extract" $true ("{0} ({1:N1} MB)" -f $dest, ($bytes / 1MB))
    }
    Remove-Item $quar -Recurse -Force -ErrorAction SilentlyContinue
    Initialize-AivEnvironment   # refresh PATH now that tool folders exist

    # versions and licence files
    function First([scriptblock]$b) { try { ((& $b 2>&1 | Out-String).Trim() -split "`r?`n")[0] } catch { "ERROR: $($_.Exception.Message)" } }
    $v = First { & (Join-Path $tools 'uv-0.13.10\uv.exe') --version }; Step 'T1 version' ($v -match '^uv 0\.13\.10') $v
    $v = First { & (Join-Path $tools 'cpython-3.13.18\python\python.exe') --version }; Step 'T2 version' ($v -match '^Python 3\.13\.18') $v
    $v = First { & (Join-Path $tools 'postgresql-18.7.0\bin\postgres.exe') --version }; Step 'T3 version' ($v -match '18\.7') $v
    $pgc = Test-Path (Join-Path $tools 'postgresql-18.7.0\COPYRIGHT'); Step 'T3 licence file COPYRIGHT' $pgc ".tools\postgresql-18.7.0\COPYRIGHT present=$pgc"
    $v = First { & (Join-Path $tools 'mediamtx-1.21.4\mediamtx.exe') --version }; Step 'T4 version' ($v -match '1\.21\.4') $v
    $ff = (& (Join-Path $tools 'ffmpeg-n9.0.2-39-lgpl-shared\bin\ffmpeg.exe') -hide_banner -version 2>&1 | Out-String)
    $ffv = ($ff -split "`r?`n")[0]; $cfg = (($ff -split "`r?`n") | Where-Object { $_ -like 'configuration:*' }) -join ' '
    Step 'T5 version' ($ffv -match 'n9\.0\.2-39-g7adfbe40dc') $ffv
    Step 'T5 LGPL configuration' (($cfg -notmatch '--enable-gpl') -and ($cfg -match '--enable-version3')) ("enable-gpl absent=" + ($cfg -notmatch '--enable-gpl') + "; enable-version3 present=" + ($cfg -match '--enable-version3') + "; libopenh264=" + ($cfg -match 'libopenh264'))
    $lic = Join-Path $tools 'ffmpeg-n9.0.2-39-lgpl-shared\LICENSE.txt'
    $licOk = (Test-Path $lic) -and ((Get-Content $lic -Raw) -match 'GNU LESSER GENERAL PUBLIC LICENSE') -and ((Get-Content $lic -Raw) -match 'Version 3')
    Step 'T5 licence file LICENSE.txt is LGPLv3' $licOk "present and LGPLv3=$licOk"
    $v = First { & (Join-Path $tools 'caddy-2.11.9\caddy.exe') version }; Step 'T6 version' ($v -match 'v2\.11\.9') $v
    $failed = @($evidence.steps | Where-Object { -not $_.ok }).Count
    Finish ($failed -eq 0)
}

if ($Part -eq 'python') {
    $ErrorActionPreference = 'Continue'   # uv reports progress on stderr; exit codes are checked explicitly below
    $uv = Join-Path $tools 'uv-0.13.10\uv.exe'
    $py = Join-Path $tools 'cpython-3.13.18\python\python.exe'
    $venv = Join-Path $root '.local\.venv'
    $vpy = Join-Path $venv 'Scripts\python.exe'
    $lock = Join-Path $root 'scripts\locks\phase0-python.lock.txt'
    if (-not (Test-Path $uv) -or -not (Test-Path $py)) { Step 'prerequisites' $false 'uv or CPython missing; run bootstrap tools first'; Finish $false }
    if (-not (Test-Path $vpy)) {
        & $uv venv $venv --python $py
        if ($LASTEXITCODE -ne 0) { Step 'uv venv' $false "exit $LASTEXITCODE"; Finish $false }
    }
    Step 'uv venv' $true "$venv with $((& $vpy --version) 2>&1)"
    $code = Invoke-AivHeavy -Label 'uv-pip-sync' -Kind bootstrap -FilePath $uv -ArgumentList @('pip', 'sync', '--require-hashes', '--only-binary', ':all:', '--index-url', 'https://pypi.org/simple', '--python', $vpy, $lock)
    if ($code -ne 0) { Remove-Item $venv -Recurse -Force -ErrorAction SilentlyContinue; Step 'uv pip sync --require-hashes' $false "exit $code; venv deleted (see .local\runs\uv-pip-sync-*.log)"; Finish $false }
    $run = Get-ChildItem (Join-Path $root '.local\runs') -Filter 'uv-pip-sync-*.json' | Sort-Object LastWriteTime -Descending | Select-Object -First 1 | Get-Content -Raw | ConvertFrom-Json
    Step 'uv pip sync --require-hashes' $true ("exit 0; peak private {0} MB; min available {1} MB; {2} s" -f $run.peak_tree_private_mb, $run.min_available_mb, $run.duration_s)
    $freeze = & $uv pip freeze --python $vpy 2>$null
    $have = @($freeze | Where-Object { $_ -match '==' } | ForEach-Object { ($_ -replace '_', '-').ToLower() } | Sort-Object)
    $want = @([regex]::Matches((Get-Content $lock -Raw), '(?m)^([A-Za-z0-9_.\-]+)==(\S+) \\') | ForEach-Object { ("{0}=={1}" -f $_.Groups[1].Value, $_.Groups[2].Value).Replace('_', '-').ToLower() } | Sort-Object)
    $extra = @($have | Where-Object { $want -notcontains $_ }); $missing = @($want | Where-Object { $have -notcontains $_ })
    if ($extra.Count -or $missing.Count) { Remove-Item $venv -Recurse -Force; Step 'installed set equals lock' $false "extra: $($extra -join ', '); missing: $($missing -join ', '); venv deleted"; Finish $false }
    Step 'installed set equals lock' $true "$($have.Count) packages, exactly the 31 approved name==version pairs"
    $bytes = (Get-ChildItem $venv -Recurse -File -Force -ErrorAction SilentlyContinue | Measure-Object Length -Sum).Sum
    Step 'venv size' $true ("{0:N1} MB (hard-linked from .local\uv-cache)" -f ($bytes / 1MB))
    Finish $true
}

if ($Part -eq 'npm') {
    $ErrorActionPreference = 'Continue'   # pnpm reports progress on stderr; exit codes are checked explicitly below
    if ((Get-Date).ToUniversalTime() -lt [datetime]'2026-11-26T14:38:00Z') { Step 'release-age window' $false 'not before 2026-11-26 14:38 UTC (20:08 IST)'; Finish $false }
    $web = Join-Path $root '.local\spikes\web'
    New-Item -ItemType Directory -Force -Path $web | Out-Null
    Copy-Item (Join-Path $root 'scripts\locks\phase0-web\package.json') (Join-Path $web 'package.json') -Force
    Copy-Item (Join-Path $root 'scripts\locks\phase0-web\pnpm-workspace.yaml') (Join-Path $web 'pnpm-workspace.yaml') -Force
    $exp = Get-Content (Join-Path $root 'scripts\locks\phase0-npm-expected.json') -Raw | ConvertFrom-Json
    $want = @{}; foreach ($x in $exp.packages) { $want["$($x.name)@$($x.version)"] = $x.integrity }
    Push-Location $web
    try {
        & cmd.exe /c "pnpm install --lockfile-only --registry https://registry.npmjs.org/ 2>&1"
        if ($LASTEXITCODE -ne 0) { Step 'pnpm lockfile-only (metadata only)' $false "exit $LASTEXITCODE"; Finish $false }
    } finally { Pop-Location }
    $lockText = Get-Content (Join-Path $web 'pnpm-lock.yaml') -Raw
    $pkgSection = ($lockText -split '(?m)^snapshots:')[0]
    $got = @{}
    foreach ($m in [regex]::Matches($pkgSection, "(?m)^  '?(@?[^@\s':]+)@([^\s':(]+)'?:\s*\r?\n\s+resolution: \{integrity: (sha512-[A-Za-z0-9+/=]+)")) { $got["$($m.Groups[1].Value)@$($m.Groups[2].Value)"] = $m.Groups[3].Value }
    $missing = @($want.Keys | Where-Object { -not $got.ContainsKey($_) })
    $badInt = @($want.Keys | Where-Object { $got.ContainsKey($_) -and $got[$_] -ne $want[$_] })
    # pnpm records every platform-specific optional package in the lockfile (portable lockfile) but installs only
    # those matching this platform. An entry outside the approved 50 is acceptable only when it can never install on
    # win32-x64: its own os/cpu/libc excludes win32-x64, or every lockfile entry that depends on it is itself excluded.
    $blocks = @{}
    foreach ($m in [regex]::Matches($pkgSection, "(?ms)^  '?(@?[^@\s':]+@[^\s':(]+)'?:\s*\r?\n(.*?)(?=^  \S|\z)")) { $blocks[$m.Groups[1].Value] = $m.Groups[2].Value }
    $excluded = @{}
    foreach ($k in $blocks.Keys) {
        $b = $blocks[$k]
        $os = if ($b -match 'os: \[([^\]]*)\]') { $matches[1] } else { $null }
        $cpu = if ($b -match 'cpu: \[([^\]]*)\]') { $matches[1] } else { $null }
        $libc = $b -match 'libc: \['
        if (($os -and $os -notmatch '(^|[\s,])win32') -or ($cpu -and $cpu -notmatch '(^|[\s,])x64') -or $libc) { $excluded[$k] = $true }
    }
    $snapSection = if ($lockText -match '(?ms)^snapshots:\s*\r?\n(.*)\z') { $matches[1] } else { '' }
    $snaps = @{}
    foreach ($m in [regex]::Matches($snapSection, "(?ms)^  '?(@?[^@\s':]+@[^\s':(]+)[^\r\n]*?:\s*\r?\n(.*?)(?=^  \S|\z)")) { $snaps[$m.Groups[1].Value] = $m.Groups[2].Value }
    $changed = $true
    while ($changed) {
        $changed = $false
        foreach ($k in @($got.Keys | Where-Object { -not $want.ContainsKey($_) -and -not $excluded.ContainsKey($_) })) {
            $i = $k.LastIndexOf('@'); $n = $k.Substring(0, $i); $v = $k.Substring($i + 1)
            $pat = "(?m)^\s+'?" + [regex]::Escape($n) + "'?: " + [regex]::Escape($v) + '(\(|\s*$)'
            $dependents = @($snaps.Keys | Where-Object { $snaps[$_] -match $pat })
            if ($dependents.Count -gt 0 -and @($dependents | Where-Object { -not $excluded.ContainsKey($_) }).Count -eq 0) { $excluded[$k] = $true; $changed = $true }
        }
    }
    $extraAll = @($got.Keys | Where-Object { -not $want.ContainsKey($_) })
    $extraInstallable = @($extraAll | Where-Object { -not $excluded.ContainsKey($_) })
    if ($missing.Count -or $badInt.Count -or $extraInstallable.Count) {
        Step 'pnpm-lock.yaml: approved 50 present, nothing else installable' $false "missing: $($missing -join ', '); integrity differs: $($badInt -join ', '); extra installable on win32-x64: $($extraInstallable -join ', ')"; Finish $false
    }
    Step 'pnpm-lock.yaml: approved 50 present, nothing else installable' $true "all 50 approved name@version pairs present with identical SHA-512 integrity; $($extraAll.Count) other entries are platform-restricted optional packages (os/cpu/libc exclude win32-x64, or only required by such packages) that pnpm records for portability but never installs here"
    $code = Invoke-AivHeavy -Label 'pnpm-install' -Kind bootstrap -FilePath 'cmd.exe' -ArgumentList @('/c', 'pnpm', 'install', '--frozen-lockfile', '--ignore-scripts', '--registry', 'https://registry.npmjs.org/') -WorkingDirectory $web
    if ($code -ne 0) { Remove-Item (Join-Path $web 'node_modules') -Recurse -Force -ErrorAction SilentlyContinue; Step 'pnpm install --frozen-lockfile --ignore-scripts' $false "exit $code; node_modules deleted"; Finish $false }
    $run = Get-ChildItem (Join-Path $root '.local\runs') -Filter 'pnpm-install-*.json' | Sort-Object LastWriteTime -Descending | Select-Object -First 1 | Get-Content -Raw | ConvertFrom-Json
    Step 'pnpm install --frozen-lockfile --ignore-scripts' $true ("exit 0; peak private {0} MB; min available {1} MB; {2} s" -f $run.peak_tree_private_mb, $run.min_available_mb, $run.duration_s)
    $dirs = @(Get-ChildItem (Join-Path $web 'node_modules\.pnpm') -Directory | Where-Object { $_.Name -ne 'node_modules' -and $_.Name -notlike '.*' } | ForEach-Object {
        $n = ($_.Name -split '_')[0]; $i = $n.LastIndexOf('@'); ($n.Substring(0, $i) -replace '\+', '/') + '@' + $n.Substring($i + 1) } | Sort-Object -Unique)
    $extra = @($dirs | Where-Object { -not $want.ContainsKey($_) }); $missing = @($want.Keys | Where-Object { $dirs -notcontains $_ })
    if ($extra.Count -or $missing.Count) { Remove-Item (Join-Path $web 'node_modules') -Recurse -Force; Step 'installed tree equals approved 50' $false "extra: $($extra -join ', '); missing: $($missing -join ', '); node_modules deleted"; Finish $false }
    Step 'installed tree equals approved 50' $true "$($dirs.Count) packages installed, exactly the approved set"
    Finish $true
}
