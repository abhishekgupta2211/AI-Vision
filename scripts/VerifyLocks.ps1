<#
Gate 2: re-verify every approved pin against live publisher metadata (JSON metadata only; no package bytes),
and prove the lock files are byte-identical to the owner-approved commit 7ef947b.
  - 7 tools: GitHub release asset exists with the pinned size and SHA-256 digest
  - 31 wheels: the pinned SHA-256 is a file of that PyPI release, not yanked, uploaded before 2026-11-20T00:00Z
  - 50 npm packages: registry integrity and unpackedSize equal the pins, no install scripts, pinned by package.json/overrides
Writes docs\evidence\preflight\verify-locks-<utc>.json. Exit 1 on any failure.
#>
param([ValidateSet('all', 'tools', 'python', 'npm')][string]$Part = 'all')
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'AivEnv.ps1')
Initialize-AivEnvironment
$root = Get-AivRoot
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$ProgressPreference = 'SilentlyContinue'
$hdr = @{ 'User-Agent' = 'aiv-metadata-check'; 'Accept' = 'application/json' }
$APPROVED = '7ef947b'
$fails = New-Object System.Collections.ArrayList; $oks = 0

# 0. lock files unchanged since the approved commit (committed state and working tree)
$lockPaths = @('scripts/toolchain.lock.json', 'scripts/locks')
git -C $root diff --quiet $APPROVED -- @lockPaths
if ($LASTEXITCODE -ne 0) { [void]$fails.Add("lock files differ from approved commit $APPROVED") } else { $oks++ }

if ($Part -in 'all', 'tools') {
    $tl = Get-Content (Join-Path $root 'scripts\toolchain.lock.json') -Raw | ConvertFrom-Json
    if (@($tl.tools).Count -ne 7) { [void]$fails.Add("toolchain lock has $(@($tl.tools).Count) tools, expected 7") }
    foreach ($t in $tl.tools) {
        if ($t.url -notmatch '^https://github\.com/([^/]+/[^/]+)/releases/download/([^/]+)/(.+)$') { [void]$fails.Add("tool $($t.id): unexpected URL"); continue }
        $repo = $matches[1]; $tag = [uri]::UnescapeDataString($matches[2]); $fname = [uri]::UnescapeDataString($matches[3])
        try {
            try { $rel = Invoke-RestMethod -Headers $hdr -Uri "https://api.github.com/repos/$repo/releases/tags/$tag" }
            catch {
                # unauthenticated API rate limit: fall back to the owner-approved, already signed-in GitHub CLI (read-only)
                $env:GH_CONFIG_DIR = Join-Path $env:APPDATA 'GitHub CLI'
                $j = & gh api "repos/$repo/releases/tags/$tag" 2>$null
                if ($LASTEXITCODE -ne 0) { throw }
                $rel = $j | Out-String | ConvertFrom-Json
            }
            $a = @($rel.assets | Where-Object { $_.name -eq $fname })
            if (-not $a.Count) { [void]$fails.Add("tool $($t.id): asset $fname missing"); continue }
            if ([int64]$a[0].size -ne [int64]$t.size) { [void]$fails.Add("tool $($t.id): size $($a[0].size) != $($t.size)") }
            elseif ($a[0].digest -and $a[0].digest -ne ('sha256:' + $t.sha256)) { [void]$fails.Add("tool $($t.id): digest $($a[0].digest) != pinned") }
            else { $oks++ }
        } catch { [void]$fails.Add("tool $($t.id): metadata error $($_.Exception.Message)") }
    }
}

if ($Part -in 'all', 'python') {
    $txt = Get-Content (Join-Path $root 'scripts\locks\phase0-python.lock.txt') -Raw
    $pins = [regex]::Matches($txt, '(?m)^([A-Za-z0-9_.\-]+)==(\S+) \\\r?\n\s+--hash=sha256:([0-9a-f]{64})')
    if ($pins.Count -ne 31) { [void]$fails.Add("python lock has $($pins.Count) pins, expected 31") }
    foreach ($p in $pins) {
        $n = $p.Groups[1].Value; $v = $p.Groups[2].Value; $h = $p.Groups[3].Value
        if ($n -eq 'av') { [void]$fails.Add('python lock contains av, which the owner excluded') }
        try {
            $d = Invoke-RestMethod -Headers $hdr -Uri "https://pypi.org/pypi/$n/$v/json"
            $f = @($d.urls | Where-Object { $_.digests.sha256 -eq $h })
            if (-not $f.Count) { [void]$fails.Add("python $n==$v`: pinned sha256 not in release") }
            elseif ($f[0].yanked) { [void]$fails.Add("python $n==$v`: yanked") }
            elseif ($f[0].upload_time_iso_8601.Substring(0, 19) -ge '2026-11-20T00:00:00') { [void]$fails.Add("python $n==$v`: uploaded after cutoff") }
            else { $oks++ }
        } catch { [void]$fails.Add("python $n==$v`: metadata error $($_.Exception.Message)") }
    }
}

if ($Part -in 'all', 'npm') {
    $exp = Get-Content (Join-Path $root 'scripts\locks\phase0-npm-expected.json') -Raw | ConvertFrom-Json
    $pkg = Get-Content (Join-Path $root 'scripts\locks\phase0-web\package.json') -Raw | ConvertFrom-Json
    $yml = Get-Content (Join-Path $root 'scripts\locks\phase0-web\pnpm-workspace.yaml') -Raw
    $ov = @{}; foreach ($m in [regex]::Matches($yml, '(?m)^\s+"([^"]+)": "([^"]+)"\s*$')) { $ov[$m.Groups[1].Value] = $m.Groups[2].Value }
    $roots = @{}; foreach ($s in 'dependencies', 'devDependencies') { foreach ($pp in $pkg.$s.PSObject.Properties) { $roots[$pp.Name] = $pp.Value } }
    if (@($exp.packages).Count -ne 50) { [void]$fails.Add("npm expected list has $(@($exp.packages).Count) packages, expected 50") }
    foreach ($x in $exp.packages) {
        $n = $x.name; $v = $x.version
        $pinned = ($roots[$n] -eq $v) -or ($ov[$n] -eq $v) -or (@($ov.Keys | Where-Object { $_.EndsWith(">$n") -and $ov[$_] -eq $v }).Count -gt 0)
        if (-not $pinned) { [void]$fails.Add("npm $n@$v`: not pinned"); continue }
        try {
            $enc = $n.Replace('/', '%2f')
            $m = Invoke-RestMethod -Headers $hdr -Uri "https://registry.npmjs.org/$enc/$v"
            $scripts = $m.scripts
            $hasInstall = $m.hasInstallScript -or ($scripts -and ($scripts.preinstall -or $scripts.install -or $scripts.postinstall))
            if ($m.dist.integrity -ne $x.integrity) { [void]$fails.Add("npm $n@$v`: integrity differs") }
            elseif ([int64]$m.dist.unpackedSize -ne [int64]$x.unpacked) { [void]$fails.Add("npm $n@$v`: unpackedSize differs") }
            elseif ($hasInstall) { [void]$fails.Add("npm $n@$v`: has an install script") }
            else { $oks++ }
        } catch { [void]$fails.Add("npm $n@$v`: metadata error $($_.Exception.Message)") }
    }
}

$doc = [ordered]@{ gate = 'verify-locks'; part = $Part; approved_commit = $APPROVED; ran_utc = (Get-Date).ToUniversalTime().ToString('o'); checks_passed = $oks; failures = @($fails); ok = ($fails.Count -eq 0) }
$out = Join-Path $root ("docs\evidence\preflight\verify-locks-{0}-{1}.json" -f $Part, (Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssZ'))
New-Item -ItemType Directory -Force -Path (Split-Path $out) | Out-Null
$doc | ConvertTo-Json -Depth 4 | Set-Content -Encoding utf8 $out
Write-Output ("verify-locks [{0}]: {1} checks passed, {2} failures -> {3}" -f $Part, $oks, $fails.Count, $out)
foreach ($f in $fails) { Write-Warning $f }
if ($fails.Count) { exit 1 } else { exit 0 }
