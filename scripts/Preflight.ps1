<#
Gate 1: read-only pre-flight before any download or install.
Checks D: free space (>= 10 GiB), RAM, planned ports free and not reserved, VC++ runtime, Smart App Control,
and takes a system snapshot. Writes docs\evidence\preflight\preflight-<utc>.json. Exit 1 on failure.
#>
param([string]$SnapshotName = 'pre-install')
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'AivEnv.ps1')
. (Join-Path $PSScriptRoot 'Heavy.ps1')
Initialize-AivEnvironment
$root = Get-AivRoot
$fail = @(); $checks = [ordered]@{}

$g = Test-AivGuard -Kind bootstrap
$checks.guard = $g
if (-not $g.Ok) { $fail += "guard: " + ($g.Reasons -join '; ') }

$ports = 15432, 8554, 8322, 8889, 8189, 9997, 9998, 18554, 19997, 19998, 10554, 10555, 29997, 8020, 18322, 18900, 18443, 8000, 8030, 3100, 8443, 2019
$tcp = @(Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object { $ports -contains $_.LocalPort } | ForEach-Object { $_.LocalPort })
$udp = @(Get-NetUDPEndpoint -ErrorAction SilentlyContinue | Where-Object { $ports -contains $_.LocalPort } | ForEach-Object { $_.LocalPort })
$reserved = @()
foreach ($proto in 'tcp', 'udp') {
    foreach ($line in (netsh interface ipv4 show excludedportrange protocol=$proto)) {
        if ($line -match '^\s*(\d+)\s+(\d+)') { $lo = [int]$matches[1]; $hi = [int]$matches[2]; foreach ($p in $ports) { if ($p -ge $lo -and $p -le $hi) { $reserved += "$proto/$p" } } }
    }
}
$checks.ports = [ordered]@{ planned = $ports; tcp_in_use = $tcp; udp_in_use = $udp; reserved = $reserved }
if ($tcp.Count -or $udp.Count -or $reserved.Count) { $fail += "ports in use or reserved: tcp=$($tcp -join ',') udp=$($udp -join ',') reserved=$($reserved -join ',')" }

$vc = foreach ($f in 'msvcp140.dll', 'vcruntime140.dll', 'vcruntime140_1.dll') { $p = "C:\Windows\System32\$f"; [pscustomobject]@{ file = $f; present = (Test-Path $p); version = $(if (Test-Path $p) { (Get-Item $p).VersionInfo.FileVersion } else { $null }) } }
$checks.vc_runtime = $vc
if (@($vc | Where-Object { -not $_.present }).Count) { $fail += 'VC++ runtime missing' }

$sac = $null
try { $sac = (Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\CI\Policy' -Name VerifiedAndReputablePolicyState -ErrorAction Stop).VerifiedAndReputablePolicyState } catch { $sac = 0 }
$checks.smart_app_control_state = $sac
if ($sac -eq 1) { $fail += 'Smart App Control is ON (unsigned tools would be blocked); owner decision needed' }

$checks.execution_policy_current_user = (Get-ExecutionPolicy -Scope CurrentUser).ToString()
$checks.npm_step_allowed_utc = '2026-11-26T14:38:00Z'
$checks.npm_step_allowed_now = ((Get-Date).ToUniversalTime() -ge [datetime]'2026-11-26T14:38:00Z')

& (Join-Path $PSScriptRoot 'Audit.ps1') snapshot $SnapshotName | Out-Null
$checks.snapshot = ".local\preflight\$SnapshotName.json"

$doc = [ordered]@{ gate = 'preflight'; ran_utc = (Get-Date).ToUniversalTime().ToString('o'); commit = (git -C $root rev-parse --short HEAD); ok = ($fail.Count -eq 0); failures = $fail; checks = $checks }
$out = Join-Path $root ("docs\evidence\preflight\preflight-{0}.json" -f (Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssZ'))
New-Item -ItemType Directory -Force -Path (Split-Path $out) | Out-Null
$doc | ConvertTo-Json -Depth 6 | Set-Content -Encoding utf8 $out
Write-Output ("preflight ok={0}; D: free {1} GiB; RAM available {2} MB; commit {3} %; ports free={4}; VC++ ok={5}; SAC={6} -> {7}" -f $doc.ok, $g.DiskFreeGiB, $g.AvailableMB, $g.CommitPct, (-not ($tcp.Count -or $udp.Count -or $reserved.Count)), (-not @($vc | Where-Object { -not $_.present }).Count), $sac, $out)
foreach ($f in $fail) { Write-Warning $f }
if ($fail.Count) { exit 1 } else { exit 0 }
