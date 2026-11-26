# Technobren AI Vision: heavy-job lock, RAM guard and disk-space guard (D-012). Dot-source only.
#
# Rules:
#   - one heavy job at a time (exclusive file lock .local\locks\heavy.lock); wait at most 480 s, then exit 75
#   - RAM: warn below 700 MB available; refuse below 200 MB available or above 90 % committed (exit 76)
#   - disk: refuse a heavy job when the repository drive has less than 8 GiB free, and bootstrap below 10 GiB (exit 77)
#   - while the job runs, sample available RAM, commit % and the job's process-tree private bytes every 2 s;
#     mark the run PARTIAL when available RAM stays below 200 MB for more than 10 s
#   - every run writes .local\runs\<label>-<utc>.json
# Test hooks (only when AIV_TEST_MODE=1): AIV_TEST_AVAILABLE_MB, AIV_TEST_COMMIT_PCT, AIV_TEST_DISK_FREE_GB,
#   AIV_TEST_SAMPLER_AVAILABLE_MB (fixed value reported by the sampler), AIV_HEAVY_WAIT_S (lock wait).

$script:AivWarnMB = 700
$script:AivRefuseMB = 200
$script:AivRefuseCommitPct = 90
$script:AivHeavyMinDiskGiB = 8
$script:AivBootstrapMinDiskGiB = 10
$script:AivLockWaitS = 480
$script:AivSampleS = 2
$script:AivPartialAfterS = 10

function Get-AivTestValue([string]$Name) {
    if ($env:AIV_TEST_MODE -eq '1') {
        $v = [Environment]::GetEnvironmentVariable($Name, 'Process')
        if ($v) { return [double]$v }
    }
    return $null
}

function Get-AivMemory {
    $avail = Get-AivTestValue 'AIV_TEST_AVAILABLE_MB'
    $commit = Get-AivTestValue 'AIV_TEST_COMMIT_PCT'
    if ($null -eq $avail) { $avail = (New-Object System.Diagnostics.PerformanceCounter('Memory', 'Available MBytes')).NextValue() }
    if ($null -eq $commit) { $commit = (New-Object System.Diagnostics.PerformanceCounter('Memory', '% Committed Bytes In Use')).NextValue() }
    return [pscustomobject]@{ AvailableMB = [math]::Round($avail, 0); CommitPct = [math]::Round($commit, 1) }
}

function Get-AivDiskFreeGiB {
    $t = Get-AivTestValue 'AIV_TEST_DISK_FREE_GB'
    if ($null -ne $t) { return $t }
    $root = if ($env:AIV_ROOT) { $env:AIV_ROOT } else { (Get-Location).Path }
    $drive = (Split-Path -Qualifier $root)
    $d = Get-CimInstance Win32_LogicalDisk -Filter "DeviceID='$drive'"
    return [math]::Round($d.FreeSpace / 1GB, 2)
}

function Test-AivGuard {
    param([ValidateSet('heavy', 'bootstrap')][string]$Kind = 'heavy')
    $m = Get-AivMemory
    $disk = Get-AivDiskFreeGiB
    $minDisk = if ($Kind -eq 'bootstrap') { $script:AivBootstrapMinDiskGiB } else { $script:AivHeavyMinDiskGiB }
    $reasons = @(); $warnings = @(); $code = 0
    if ($m.AvailableMB -lt $script:AivRefuseMB) { $reasons += "available RAM $($m.AvailableMB) MB < $($script:AivRefuseMB) MB"; $code = 76 }
    if ($m.CommitPct -gt $script:AivRefuseCommitPct) { $reasons += "commit $($m.CommitPct) % > $($script:AivRefuseCommitPct) %"; $code = 76 }
    if ($disk -lt $minDisk) { $reasons += "disk free $disk GiB < $minDisk GiB"; if ($code -eq 0) { $code = 77 } }
    if ($code -eq 0 -and $m.AvailableMB -lt $script:AivWarnMB) { $warnings += "available RAM $($m.AvailableMB) MB < $($script:AivWarnMB) MB (warning)" }
    return [pscustomobject]@{ Ok = ($code -eq 0); ExitCode = $code; AvailableMB = $m.AvailableMB; CommitPct = $m.CommitPct; DiskFreeGiB = $disk; Kind = $Kind; Reasons = $reasons; Warnings = $warnings }
}

function Get-AivProcessTreeBytes([int]$RootPid) {
    $all = Get-CimInstance Win32_Process -Property ProcessId, ParentProcessId, PrivatePageCount, WorkingSetSize, Name
    $children = @{}
    foreach ($p in $all) {
        $pp = [int]$p.ParentProcessId
        if (-not $children.ContainsKey($pp)) { $children[$pp] = New-Object System.Collections.ArrayList }
        [void]$children[$pp].Add($p)
    }
    $byPid = @{}; foreach ($p in $all) { $byPid[[int]$p.ProcessId] = $p }
    $stack = New-Object System.Collections.Stack; $stack.Push($RootPid)
    $private = [int64]0; $ws = [int64]0; $count = 0; $seen = @{}
    while ($stack.Count -gt 0) {
        $id = [int]$stack.Pop()
        if ($seen.ContainsKey($id)) { continue }
        $seen[$id] = $true
        if ($byPid.ContainsKey($id)) { $private += [int64]$byPid[$id].PrivatePageCount; $ws += [int64]$byPid[$id].WorkingSetSize; $count++ }
        if ($children.ContainsKey($id)) { foreach ($c in $children[$id]) { $stack.Push([int]$c.ProcessId) } }
    }
    return [pscustomobject]@{ PrivateMB = [math]::Round($private / 1MB, 1); WorkingSetMB = [math]::Round($ws / 1MB, 1); Processes = $count }
}

function Invoke-AivHeavy {
    <#
    Runs one heavy command under the lock and guards. Returns the exit code:
    the command's own code, 75 lock timeout, 76 RAM refusal, 77 disk refusal.
    #>
    param(
        [Parameter(Mandatory)][string]$Label,
        [Parameter(Mandatory)][string]$FilePath,
        [string[]]$ArgumentList = @(),
        [ValidateSet('heavy', 'bootstrap')][string]$Kind = 'heavy',
        [string]$WorkingDirectory = $env:AIV_ROOT
    )
    $root = $env:AIV_ROOT
    # Start-Process joins arguments with spaces; quote any argument that contains whitespace or quotes (repo path has a space)
    $ArgumentList = @($ArgumentList | ForEach-Object { if ($_ -match '[\s"]') { '"' + ($_ -replace '"', '\"') + '"' } else { $_ } })
    $lockPath = Join-Path $root '.local\locks\heavy.lock'
    $runsDir = Join-Path $root '.local\runs'
    New-Item -ItemType Directory -Force -Path (Split-Path $lockPath), $runsDir | Out-Null
    $wait = $script:AivLockWaitS
    $tw = Get-AivTestValue 'AIV_HEAVY_WAIT_S'; if ($null -ne $tw) { $wait = [int]$tw }
    $stamp = (Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssZ')
    $safeLabel = ($Label -replace '[^A-Za-z0-9_.-]', '_')
    $record = [ordered]@{ label = $Label; kind = $Kind; command = (@($FilePath) + $ArgumentList) -join ' '; started_utc = (Get-Date).ToUniversalTime().ToString('o') }

    # 1. lock
    $fs = $null; $t0 = Get-Date
    while ($true) {
        try { $fs = [System.IO.File]::Open($lockPath, 'OpenOrCreate', 'ReadWrite', 'None'); break }
        catch {
            if (((Get-Date) - $t0).TotalSeconds -ge $wait) {
                $record.status = 'LOCK_TIMEOUT'; $record.exit_code = 75; $record.lock_wait_s = [math]::Round(((Get-Date) - $t0).TotalSeconds, 1)
                $record | ConvertTo-Json | Set-Content -Encoding utf8 (Join-Path $runsDir "$safeLabel-$stamp.json")
                Write-Warning "heavy lock busy for $wait s; exiting 75"
                return 75
            }
            Start-Sleep -Seconds 2
        }
    }
    $record.lock_wait_s = [math]::Round(((Get-Date) - $t0).TotalSeconds, 1)
    try {
        $bytes = [Text.Encoding]::UTF8.GetBytes("$PID $Label $stamp"); $fs.SetLength(0); $fs.Write($bytes, 0, $bytes.Length); $fs.Flush()
        # 2. guards
        $g = Test-AivGuard -Kind $Kind
        $record.guard_before = $g
        foreach ($w in $g.Warnings) { Write-Warning $w }
        if (-not $g.Ok) {
            $record.status = 'REFUSED'; $record.exit_code = $g.ExitCode
            Write-Warning ("guard refused: " + ($g.Reasons -join '; '))
            $record | ConvertTo-Json -Depth 5 | Set-Content -Encoding utf8 (Join-Path $runsDir "$safeLabel-$stamp.json")
            return $g.ExitCode
        }
        # 3. run with sampling
        $out = Join-Path $runsDir "$safeLabel-$stamp.out.log"; $err = Join-Path $runsDir "$safeLabel-$stamp.err.log"
        $sp = @{ FilePath = $FilePath; PassThru = $true; NoNewWindow = $true; RedirectStandardOutput = $out; RedirectStandardError = $err; WorkingDirectory = $WorkingDirectory }
        if ($ArgumentList.Count -gt 0) { $sp.ArgumentList = $ArgumentList }
        $proc = Start-Process @sp
        $null = $proc.Handle   # cache the handle now; without it Windows PowerShell 5.1 loses ExitCode for redirected processes
        $samples = New-Object System.Collections.ArrayList
        $lowSince = $null; $partial = $false; $minAvail = [double]::MaxValue; $peakPrivate = 0; $peakWs = 0; $maxCommit = 0
        $fixedSampler = Get-AivTestValue 'AIV_TEST_SAMPLER_AVAILABLE_MB'
        while (-not $proc.HasExited) {
            $m = Get-AivMemory
            $avail = if ($null -ne $fixedSampler) { $fixedSampler } else { $m.AvailableMB }
            $tree = Get-AivProcessTreeBytes $proc.Id
            $now = Get-Date
            [void]$samples.Add([pscustomobject]@{ t = [math]::Round(($now - $t0).TotalSeconds, 1); available_mb = $avail; commit_pct = $m.CommitPct; tree_private_mb = $tree.PrivateMB; tree_ws_mb = $tree.WorkingSetMB; tree_processes = $tree.Processes })
            if ($avail -lt $minAvail) { $minAvail = $avail }
            if ($tree.PrivateMB -gt $peakPrivate) { $peakPrivate = $tree.PrivateMB }
            if ($tree.WorkingSetMB -gt $peakWs) { $peakWs = $tree.WorkingSetMB }
            if ($m.CommitPct -gt $maxCommit) { $maxCommit = $m.CommitPct }
            if ($avail -lt $script:AivRefuseMB) {
                if ($null -eq $lowSince) { $lowSince = $now }
                elseif (($now - $lowSince).TotalSeconds -gt $script:AivPartialAfterS) { $partial = $true }
            } else { $lowSince = $null }
            Start-Sleep -Seconds $script:AivSampleS
        }
        $proc.WaitForExit()
        $code = $proc.ExitCode
        $record.ended_utc = (Get-Date).ToUniversalTime().ToString('o')
        $record.duration_s = [math]::Round(((Get-Date) - $t0).TotalSeconds - $record.lock_wait_s, 1)
        $record.exit_code = $code
        $record.status = if ($partial) { 'PARTIAL' } elseif ($code -eq 0) { 'OK' } else { 'FAILED' }
        $record.min_available_mb = if ($samples.Count) { $minAvail } else { $null }
        $record.peak_tree_private_mb = $peakPrivate
        $record.peak_tree_working_set_mb = $peakWs
        $record.max_commit_pct = $maxCommit
        $record.samples = $samples
        $record.stdout_log = $out; $record.stderr_log = $err
        $record | ConvertTo-Json -Depth 5 | Set-Content -Encoding utf8 (Join-Path $runsDir "$safeLabel-$stamp.json")
        if ($partial) { Write-Warning "run marked PARTIAL: available RAM below $($script:AivRefuseMB) MB for more than $($script:AivPartialAfterS) s" }
        return $code
    }
    finally {
        if ($fs) { $fs.Close() }
    }
}
