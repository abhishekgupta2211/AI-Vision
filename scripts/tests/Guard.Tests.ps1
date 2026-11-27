<#
Tests for the heavy-job lock, RAM guard and disk guard (Phase 0 acceptance, D-012).
Run: scripts\aiv.ps1 test guard          (fast suite, about 1 minute)
     scripts\tests\Guard.Tests.ps1 -Full480   (also proves the real 480 s lock wait then exit 75; about 8 minutes)
Writes docs\evidence\guard\guard-tests[-full480].json
#>
param([switch]$Full480)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '..\AivEnv.ps1')
. (Join-Path $PSScriptRoot '..\Heavy.ps1')
Initialize-AivEnvironment
$root = Get-AivRoot
$results = New-Object System.Collections.ArrayList
$ps = (Get-Command powershell.exe).Source

function Reset-TestEnv {
    foreach ($n in 'AIV_TEST_MODE', 'AIV_TEST_AVAILABLE_MB', 'AIV_TEST_COMMIT_PCT', 'AIV_TEST_DISK_FREE_GB', 'AIV_TEST_SAMPLER_AVAILABLE_MB', 'AIV_HEAVY_WAIT_S') {
        [Environment]::SetEnvironmentVariable($n, $null, 'Process')
    }
}
function Add-Result([string]$Name, [bool]$Pass, [string]$Detail) {
    [void]$results.Add([pscustomobject]@{ test = $Name; pass = $Pass; detail = $Detail })
    $mark = if ($Pass) { 'PASS' } else { 'FAIL' }
    Write-Output ("[{0}] {1}: {2}" -f $mark, $Name, $Detail)
}
function Get-LatestRun([string]$Label) {
    $f = Get-ChildItem (Join-Path $root '.local\runs') -Filter "$Label-*.json" | Sort-Object LastWriteTime -Descending | Select-Object -First 1
    return (Get-Content $f.FullName -Raw | ConvertFrom-Json)
}
function Start-LockHolder([int]$Seconds) {
    $lock = Join-Path $root '.local\locks\heavy.lock'
    $cmd = "`$f=[IO.File]::Open('$lock','OpenOrCreate','ReadWrite','None'); Start-Sleep -Seconds $Seconds; `$f.Close()"
    $p = Start-Process $ps -ArgumentList '-NoProfile', '-Command', $cmd -PassThru -WindowStyle Hidden
    Start-Sleep -Seconds 2
    return $p
}

if (-not $Full480) {
    # --- guard decisions (simulated measurements)
    Reset-TestEnv; $env:AIV_TEST_MODE = '1'
    $env:AIV_TEST_AVAILABLE_MB = '150'; $env:AIV_TEST_COMMIT_PCT = '50'; $env:AIV_TEST_DISK_FREE_GB = '100'
    $g = Test-AivGuard; Add-Result 'refuse below 200 MB available' ($g.ExitCode -eq 76 -and -not $g.Ok) ("exit $($g.ExitCode)")
    $env:AIV_TEST_AVAILABLE_MB = '199'; $g = Test-AivGuard; Add-Result 'refuse at 199 MB' ($g.ExitCode -eq 76) ("exit $($g.ExitCode)")
    $env:AIV_TEST_AVAILABLE_MB = '200'; $g = Test-AivGuard; Add-Result 'allow at 200 MB with warning' ($g.Ok -and $g.Warnings.Count -eq 1) ("ok=$($g.Ok) warnings=$($g.Warnings.Count)")
    $env:AIV_TEST_AVAILABLE_MB = '699'; $g = Test-AivGuard; Add-Result 'warn below 700 MB' ($g.Ok -and $g.Warnings.Count -eq 1) ("warnings=$($g.Warnings -join ';')")
    $env:AIV_TEST_AVAILABLE_MB = '700'; $g = Test-AivGuard; Add-Result 'no warning at 700 MB' ($g.Ok -and $g.Warnings.Count -eq 0) ("warnings=$($g.Warnings.Count)")
    $env:AIV_TEST_AVAILABLE_MB = '2000'; $env:AIV_TEST_COMMIT_PCT = '90.1'; $g = Test-AivGuard; Add-Result 'refuse above 90 % commit' ($g.ExitCode -eq 76) ("exit $($g.ExitCode)")
    $env:AIV_TEST_COMMIT_PCT = '90'; $g = Test-AivGuard; Add-Result 'allow at 90 % commit' ($g.Ok) ("ok=$($g.Ok)")
    $env:AIV_TEST_COMMIT_PCT = '50'; $env:AIV_TEST_DISK_FREE_GB = '7.9'; $g = Test-AivGuard -Kind heavy; Add-Result 'heavy refuses below 8 GiB disk' ($g.ExitCode -eq 77) ("exit $($g.ExitCode)")
    $env:AIV_TEST_DISK_FREE_GB = '9'; $g = Test-AivGuard -Kind heavy; Add-Result 'heavy allows 9 GiB disk' ($g.Ok) ("ok=$($g.Ok)")
    $g = Test-AivGuard -Kind bootstrap; Add-Result 'bootstrap refuses below 10 GiB disk' ($g.ExitCode -eq 77) ("exit $($g.ExitCode)")
    $env:AIV_TEST_DISK_FREE_GB = '10'; $g = Test-AivGuard -Kind bootstrap; Add-Result 'bootstrap allows 10 GiB disk' ($g.Ok) ("ok=$($g.Ok)")

    # --- refusal must not start the command
    $marker = Join-Path $env:TEMP 'aiv-guard-marker.txt'; Remove-Item $marker -ErrorAction SilentlyContinue
    $env:AIV_TEST_AVAILABLE_MB = '150'; $env:AIV_TEST_DISK_FREE_GB = '100'
    $code = Invoke-AivHeavy -Label 'test-refuse' -FilePath $ps -ArgumentList '-NoProfile', '-Command', "Set-Content -Path '$marker' -Value x"
    Add-Result 'refused job does not run' ($code -eq 76 -and -not (Test-Path $marker)) ("exit $code, marker exists=$(Test-Path $marker)")

    # --- real measurements: success, exit-code passthrough, sampling
    Reset-TestEnv
    $code = Invoke-AivHeavy -Label 'test-ok' -FilePath $ps -ArgumentList '-NoProfile', '-Command', 'Start-Sleep -Seconds 5; exit 0'
    $r = Get-LatestRun 'test-ok'
    Add-Result 'successful job: exit 0, status OK, samples recorded' ($code -eq 0 -and $r.status -eq 'OK' -and @($r.samples).Count -ge 2 -and $r.peak_tree_private_mb -gt 0) ("exit $code status $($r.status) samples $(@($r.samples).Count) peak_private $($r.peak_tree_private_mb) MB min_avail $($r.min_available_mb) MB")
    $code = Invoke-AivHeavy -Label 'test-fail' -FilePath $ps -ArgumentList '-NoProfile', '-Command', 'exit 3'
    $r = Get-LatestRun 'test-fail'
    Add-Result 'exit code passthrough (3), status FAILED' ($code -eq 3 -and $r.status -eq 'FAILED') ("exit $code status $($r.status)")

    # --- PARTIAL marking: sampler reports 150 MB for 16 s
    Reset-TestEnv; $env:AIV_TEST_MODE = '1'; $env:AIV_TEST_SAMPLER_AVAILABLE_MB = '150'
    $code = Invoke-AivHeavy -Label 'test-partial' -FilePath $ps -ArgumentList '-NoProfile', '-Command', 'Start-Sleep -Seconds 16; exit 0'
    $r = Get-LatestRun 'test-partial'
    Add-Result 'available < 200 MB for > 10 s marks PARTIAL' ($r.status -eq 'PARTIAL') ("status $($r.status) samples $(@($r.samples).Count)")
    $env:AIV_TEST_SAMPLER_AVAILABLE_MB = $null
    $code = Invoke-AivHeavy -Label 'test-notpartial' -FilePath $ps -ArgumentList '-NoProfile', '-Command', 'Start-Sleep -Seconds 6; exit 0'
    $r = Get-LatestRun 'test-notpartial'
    Add-Result 'normal run not PARTIAL' ($r.status -eq 'OK') ("status $($r.status)")

    # --- lock: second job waits, then times out with 75 (short wait in test mode)
    Reset-TestEnv; $env:AIV_TEST_MODE = '1'; $env:AIV_HEAVY_WAIT_S = '6'
    $holder = Start-LockHolder 30
    $t0 = Get-Date
    $code = Invoke-AivHeavy -Label 'test-lockwait' -FilePath $ps -ArgumentList '-NoProfile', '-Command', 'exit 0'
    $el = [math]::Round(((Get-Date) - $t0).TotalSeconds, 1)
    Stop-Process -Id $holder.Id -Force -ErrorAction SilentlyContinue
    Add-Result 'busy lock: exit 75 after the wait limit' ($code -eq 75 -and $el -ge 6) ("exit $code after $el s (limit 6 s in test mode; 480 s in normal mode)")
    Start-Sleep -Seconds 1
    Reset-TestEnv
    $code = Invoke-AivHeavy -Label 'test-lockfree' -FilePath $ps -ArgumentList '-NoProfile', '-Command', 'exit 0'
    Add-Result 'lock released after holder exits' ($code -eq 0) ("exit $code")
    Reset-TestEnv
    $out = 'docs\evidence\guard\guard-tests.json'
}
else {
    Reset-TestEnv
    $holder = Start-LockHolder 520
    $t0 = Get-Date
    $code = Invoke-AivHeavy -Label 'test-lock480' -FilePath $ps -ArgumentList '-NoProfile', '-Command', 'exit 0'
    $el = [math]::Round(((Get-Date) - $t0).TotalSeconds, 1)
    Stop-Process -Id $holder.Id -Force -ErrorAction SilentlyContinue
    Add-Result 'real 480 s lock wait then exit 75' ($code -eq 75 -and $el -ge 480 -and $el -lt 500) ("exit $code after $el s")
    $out = 'docs\evidence\guard\guard-tests-full480.json'
}

$failed = @($results | Where-Object { -not $_.pass }).Count
$doc = [ordered]@{ id = 'GUARD'; suite = $(if ($Full480) { 'full480' } else { 'fast' }); level = 'L1'; simulated = @($(if ($Full480) { @() } else { @('injected memory, commit and disk readings (AIV_TEST_MODE) for the refusal, warning and PARTIAL cases') })); status = $(if ($failed -ne 0) { 'FAIL' } elseif ($Full480) { 'PASS-LOCAL' } else { 'PASS-SIMULATED' })
    commit = (git -C $root rev-parse --short HEAD); ran_utc = (Get-Date).ToUniversalTime().ToString('o'); passed = $results.Count - $failed; failed = $failed; results = $results }
New-Item -ItemType Directory -Force -Path (Join-Path $root 'docs\evidence\guard') | Out-Null
$doc | ConvertTo-Json -Depth 5 | Set-Content -Encoding utf8 (Join-Path $root $out)
Write-Output ("{0} passed, {1} failed -> {2}" -f ($results.Count - $failed), $failed, $out)
if ($failed -gt 0) { exit 1 } else { exit 0 }
