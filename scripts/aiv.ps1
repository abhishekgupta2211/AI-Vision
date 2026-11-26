<#
Technobren AI Vision developer CLI (Phase 0).

Usage:
  scripts\aiv.ps1 env                         show the per-process environment
  scripts\aiv.ps1 guard [heavy|bootstrap]     RAM and disk guard check (no lock)
  scripts\aiv.ps1 heavy -Label <name> -- <exe> [args...]
                                              run one heavy job under the lock and guards
  scripts\aiv.ps1 preflight                   read-only pre-install gate
  scripts\aiv.ps1 verify-locks                re-verify all 88 pins against live publisher metadata
  scripts\aiv.ps1 bootstrap tools|python|npm [-Accept]
  scripts\aiv.ps1 audit snapshot <name> | audit compare <before> <after>
  scripts\aiv.ps1 doctor [-Strict]            toolchain, hashes and environment check
  scripts\aiv.ps1 test guard|repo|spikes [pytest args]

Exit codes: 0 ok, 1 failure, 75 heavy lock timeout, 76 RAM guard refusal, 77 disk guard refusal.
#>
# No param() block: switches such as -Accept and -Strict are parsed here and passed on explicitly.
$all = @($args)
$Command = 'help'; if ($all.Count -gt 0) { $Command = [string]$all[0] }
[string[]]$Rest = @(); if ($all.Count -gt 1) { [string[]]$Rest = @($all[1..($all.Count - 1)]) }   # direct assignment keeps one-element arrays as arrays
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'AivEnv.ps1')
. (Join-Path $PSScriptRoot 'Heavy.ps1')
Initialize-AivEnvironment
$root = Get-AivRoot

switch ($Command) {
    'help' { Get-Help $MyInvocation.MyCommand.Path; exit 0 }
    'env' {
        Get-ChildItem env: | Where-Object { $_.Name -match '^(AIV_|UV_|npm_config_|XDG_|PLAYWRIGHT_|NEXT_TELEMETRY|TEMP$|TMP$|PYTHONNOUSERSITE)' } |
            Sort-Object Name | ForEach-Object { "{0}={1}" -f $_.Name, $_.Value }
        exit 0
    }
    'guard' {
        $kind = if ($Rest.Count -gt 0) { $Rest[0] } else { 'heavy' }
        $g = Test-AivGuard -Kind $kind
        $g | ConvertTo-Json
        exit $g.ExitCode
    }
    'heavy' {
        # PowerShell consumes a bare '--' when calling a script, so the separator is optional: the command starts after the label
        $li = [array]::IndexOf($Rest, '-Label')
        if ($li -lt 0 -or $li + 2 -ge $Rest.Count + 1) { Write-Error 'usage: aiv heavy -Label <name> [--] <exe> [args...]'; exit 1 }
        $label = $Rest[$li + 1]; $i = $li + 2
        if ($i -lt $Rest.Count -and $Rest[$i] -eq '--') { $i++ }
        if ($i -ge $Rest.Count) { Write-Error 'usage: aiv heavy -Label <name> [--] <exe> [args...]'; exit 1 }
        $exe = $Rest[$i]
        [string[]]$args2 = @(); if ($Rest.Count -gt $i + 1) { [string[]]$args2 = @($Rest[($i + 1)..($Rest.Count - 1)]) }
        $code = Invoke-AivHeavy -Label $label -FilePath $exe -ArgumentList $args2
        exit $code
    }
    'preflight' { & (Join-Path $PSScriptRoot 'Preflight.ps1'); exit $LASTEXITCODE }
    'verify-locks' {
        $part = @($Rest | Where-Object { $_ -notlike '-*' })
        if ($part.Count) { & (Join-Path $PSScriptRoot 'VerifyLocks.ps1') -Part $part[0] } else { & (Join-Path $PSScriptRoot 'VerifyLocks.ps1') }
        exit $LASTEXITCODE
    }
    'bootstrap' {
        $part = @($Rest | Where-Object { $_ -notlike '-*' })
        if (-not $part.Count) { Write-Error 'usage: aiv bootstrap tools|python|npm -Accept'; exit 1 }
        & (Join-Path $PSScriptRoot 'Bootstrap.ps1') -Part $part[0] -Accept:($Rest -contains '-Accept')
        exit $LASTEXITCODE
    }
    'audit' { $p = @($Rest); & (Join-Path $PSScriptRoot 'Audit.ps1') $p[0] $p[1] $p[2]; exit $LASTEXITCODE }
    'doctor' { & (Join-Path $PSScriptRoot 'Doctor.ps1') -Strict:($Rest -contains '-Strict'); exit $LASTEXITCODE }
    'test' {
        $suite = if ($Rest.Count -gt 0) { $Rest[0] } else { 'repo' }
        [string[]]$more = @(); if ($Rest.Count -gt 1) { [string[]]$more = @($Rest[1..($Rest.Count - 1)]) }
        if ($suite -eq 'guard') { & (Join-Path $PSScriptRoot 'tests\Guard.Tests.ps1'); exit $LASTEXITCODE }
        $ErrorActionPreference = 'Continue'
        $py = Join-Path $root '.local\.venv\Scripts\python.exe'
        if (-not (Test-Path $py)) { Write-Error 'virtual environment missing; run: aiv bootstrap python -Accept'; exit 1 }
        & $py -m pytest (Join-Path $root "tests\$suite") @more
        exit $LASTEXITCODE
    }
    default { Write-Error "unknown command '$Command'; run: scripts\aiv.ps1 help"; exit 1 }
}
