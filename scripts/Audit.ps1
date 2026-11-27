<#
System footprint audit (read-only). Records counts and SHA-256 fingerprints only, so no personal values are stored.
  scripts\aiv.ps1 audit snapshot <name>          -> .local\preflight\<name>.json (git-ignored)
  scripts\aiv.ps1 audit compare <before> <after> -> prints differences; exit 1 if a protected item changed
#>
param([Parameter(Position = 0)][string]$Action = 'snapshot', [Parameter(Position = 1)][string]$A = 'snapshot', [Parameter(Position = 2)][string]$B = '')
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'AivEnv.ps1')
$dir = Join-Path (Get-AivRoot) '.local\preflight'
New-Item -ItemType Directory -Force -Path $dir | Out-Null

function Get-Sha([string]$s) { $b = [Text.Encoding]::UTF8.GetBytes($s); ([Security.Cryptography.SHA256]::Create().ComputeHash($b) | ForEach-Object { $_.ToString('x2') }) -join '' }
function Get-DirBytes([string]$p) { if (Test-Path $p) { return [int64]((Get-ChildItem $p -Recurse -File -Force -ErrorAction SilentlyContinue | Measure-Object Length -Sum).Sum) } return $null }

function New-Snapshot {
    $svc = Get-Service | Sort-Object Name | ForEach-Object { "$($_.Name)|$($_.StartType)" }
    $tasks = Get-ScheduledTask -ErrorAction SilentlyContinue | Sort-Object TaskPath, TaskName | ForEach-Object { "$($_.TaskPath)$($_.TaskName)" }
    $runU = @((Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' -ErrorAction SilentlyContinue).PSObject.Properties | Where-Object { $_.Name -notlike 'PS*' } | ForEach-Object { $_.Name })
    $runM = @((Get-ItemProperty 'HKLM:\Software\Microsoft\Windows\CurrentVersion\Run' -ErrorAction SilentlyContinue).PSObject.Properties | Where-Object { $_.Name -notlike 'PS*' } | ForEach-Object { $_.Name })
    $envU = @((Get-ItemProperty 'HKCU:\Environment').PSObject.Properties | Where-Object { $_.Name -notlike 'PS*' } | Sort-Object Name | ForEach-Object { "$($_.Name)=$($_.Value)" })
    $envM = @((Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Environment').PSObject.Properties | Where-Object { $_.Name -notlike 'PS*' } | Sort-Object Name | ForEach-Object { "$($_.Name)=$($_.Value)" })
    $fw = @(Get-NetFirewallRule -ErrorAction SilentlyContinue)
    $fwApp = @(Get-NetFirewallApplicationFilter -ErrorAction SilentlyContinue)
    $fwOurs = @($fwApp | Where-Object { $_.Program -like '*AI Vision*' }).Count
    $ourNames = 'mediamtx|caddy|postgres|ffmpeg|uv\.exe|AI Vision|aivision'
    $tasksOurs = @(Get-ScheduledTask -ErrorAction SilentlyContinue | Where-Object { ($_.Actions | ForEach-Object { "$($_.Execute) $($_.Arguments)" }) -match $ourNames }).Count
    $svcOurs = @(Get-CimInstance Win32_Service -ErrorAction SilentlyContinue | Where-Object { $_.PathName -match $ourNames }).Count
    return [ordered]@{
        taken = (Get-Date).ToUniversalTime().ToString('o')
        services_count = $svc.Count; services_sha256 = Get-Sha ($svc -join "`n"); services_for_ai_vision = $svcOurs
        scheduled_tasks_count = $tasks.Count; scheduled_tasks_sha256 = Get-Sha ($tasks -join "`n"); scheduled_tasks_for_ai_vision = $tasksOurs
        run_keys_user = $runU.Count; run_keys_machine = $runM.Count; run_keys_sha256 = Get-Sha (($runU + '|' + $runM) -join "`n")
        startup_folder_items = @(Get-ChildItem "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Startup" -Force -ErrorAction SilentlyContinue).Count
        env_user_count = $envU.Count; env_user_sha256 = Get-Sha ($envU -join "`n")
        env_machine_count = $envM.Count; env_machine_sha256 = Get-Sha ($envM -join "`n")
        firewall_rules_count = $fw.Count; firewall_rules_for_ai_vision = $fwOurs
        hkcu_python_registry_keys = @(Get-ChildItem 'HKCU:\Software\Python' -Recurse -ErrorAction SilentlyContinue).Count
        appdata_uv = Test-Path "$env:APPDATA\uv"; localappdata_uv = Test-Path "$env:LOCALAPPDATA\uv"; appdata_caddy = Test-Path "$env:APPDATA\Caddy"
        user_local_bin = Test-Path "$env:USERPROFILE\.local\bin"
        localappdata_pnpm_cache_bytes = Get-DirBytes "$env:LOCALAPPDATA\pnpm-cache"
        localappdata_ms_playwright_bytes = Get-DirBytes "$env:LOCALAPPDATA\ms-playwright"
        d_root_pnpm_store_bytes = Get-DirBytes 'D:\.pnpm-store'
        localappdata_pnpm_state = Test-Path "$env:LOCALAPPDATA\pnpm-state"
    }
}

if ($Action -eq 'snapshot') {
    $s = New-Snapshot
    $path = Join-Path $dir "$A.json"
    $s | ConvertTo-Json | Set-Content -Encoding utf8 $path
    $s | ConvertTo-Json
    exit 0
}
if ($Action -eq 'compare') {
    $x = Get-Content (Join-Path $dir "$A.json") -Raw | ConvertFrom-Json
    $y = Get-Content (Join-Path $dir "$B.json") -Raw | ConvertFrom-Json
    $protected = 'services_for_ai_vision', 'scheduled_tasks_for_ai_vision', 'run_keys_sha256', 'startup_folder_items', 'env_user_sha256', 'env_machine_sha256',
        'firewall_rules_for_ai_vision', 'hkcu_python_registry_keys', 'appdata_uv', 'localappdata_uv', 'appdata_caddy', 'user_local_bin',
        'localappdata_pnpm_cache_bytes', 'localappdata_ms_playwright_bytes', 'd_root_pnpm_store_bytes', 'localappdata_pnpm_state'
    $info = 'services_sha256', 'scheduled_tasks_sha256', 'firewall_rules_count'
    $diffs = @(); $notes = @()
    foreach ($k in $protected) {
        if (($x.PSObject.Properties.Name -contains $k) -and ($y.PSObject.Properties.Name -contains $k)) {
            if ("$($x.$k)" -ne "$($y.$k)") { $diffs += "$k : $($x.$k) -> $($y.$k)" }
        } else { $diffs += "$k : missing in one snapshot, not compared (re-baseline with the current schema)" }
    }
    foreach ($k in $info) { if ("$($x.$k)" -ne "$($y.$k)") { $notes += "$k changed ($($x.$k) -> $($y.$k)); no AI Vision entry involved unless listed above" } }
    $res = [ordered]@{ before = $A; after = $B; protected_changes = $diffs; informational = $notes; ok = ($diffs.Count -eq 0) }
    $res | ConvertTo-Json
    if ($diffs.Count -gt 0) { exit 1 } else { exit 0 }
}
Write-Error "usage: audit snapshot <name> | audit compare <before> <after>"; exit 1
