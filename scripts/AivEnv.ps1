# Technobren AI Vision: per-process environment (dot-source only).
# Every path stays inside the repository; nothing is written to system or user settings.
# Variables are set for the current PowerShell process and inherited by the child processes it starts.

$script:AivRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path

function Initialize-AivEnvironment {
    $root = $script:AivRoot
    $local = Join-Path $root '.local'
    $tools = Join-Path $root '.tools'
    foreach ($d in @('tmp', 'uv-cache', 'pnpm-store', 'pnpm-cache', 'pnpm-state', 'xdg-data', 'xdg-config', 'xdg-cache', 'xdg-state', 'ms-playwright', 'locks', 'runs', 'preflight')) {
        $p = Join-Path $local $d
        if (-not (Test-Path $p)) { New-Item -ItemType Directory -Force -Path $p | Out-Null }
    }
    $npmrc = Join-Path $local 'npmrc-empty'
    if (-not (Test-Path $npmrc)) { Set-Content -Path $npmrc -Value '' -Encoding ascii }

    $env:AIV_ROOT = $root
    $env:TEMP = Join-Path $local 'tmp'
    $env:TMP = Join-Path $local 'tmp'
    # uv: project-local cache, never download or register a Python, ignore user/system uv config
    $env:UV_CACHE_DIR = Join-Path $local 'uv-cache'
    $env:UV_PYTHON_INSTALL_DIR = Join-Path $tools 'uv-python'
    $env:UV_PYTHON_BIN_DIR = Join-Path $tools 'uv-bin'
    $env:UV_PYTHON_DOWNLOADS = 'never'
    $env:UV_PYTHON_NO_REGISTRY = '1'
    $env:UV_PYTHON_INSTALL_BIN = '0'
    $env:UV_NO_CONFIG = '1'
    $env:UV_LINK_MODE = 'hardlink'
    $env:UV_NO_PROGRESS = '1'
    $env:PYTHONNOUSERSITE = '1'
    # pnpm: project-local store, cache and state; empty user config so the user's .npmrc cannot redirect the registry
    $env:npm_config_store_dir = Join-Path $local 'pnpm-store'
    $env:npm_config_cache_dir = Join-Path $local 'pnpm-cache'
    $env:npm_config_state_dir = Join-Path $local 'pnpm-state'
    $env:npm_config_userconfig = $npmrc
    $env:npm_config_registry = 'https://registry.npmjs.org/'
    $env:npm_config_update_notifier = 'false'
    # pnpm 11 ignored the npm_config_* state redirect in Phase 0 (it wrote %LOCALAPPDATA%\pnpm-state); also set its own names and XDG_STATE_HOME
    # pnpm 11 keeps its content store under XDG_DATA_HOME (where the approved 50 packages were installed in Phase 0)
    $env:pnpm_config_store_dir = Join-Path $local 'xdg-data\pnpm\store'
    $env:pnpm_config_cache_dir = $env:npm_config_cache_dir
    $env:pnpm_config_state_dir = $env:npm_config_state_dir
    $env:pnpm_config_update_notifier = 'false'
    $env:XDG_STATE_HOME = Join-Path $local 'xdg-state'
    # Caddy and other XDG-aware tools keep data and config inside the project
    $env:XDG_DATA_HOME = Join-Path $local 'xdg-data'
    $env:XDG_CONFIG_HOME = Join-Path $local 'xdg-config'
    $env:XDG_CACHE_HOME = Join-Path $local 'xdg-cache'
    # Playwright: never download browsers; any registry file stays in the project
    $env:PLAYWRIGHT_BROWSERS_PATH = Join-Path $local 'ms-playwright'
    $env:PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD = '1'
    $env:NEXT_TELEMETRY_DISABLED = '1'

    # Tool directories first on PATH for this process only
    $bins = @(
        (Join-Path $root '.local\.venv\Scripts'),
        (Join-Path $tools 'uv-0.13.10'),
        (Join-Path $tools 'cpython-3.13.18\python'),
        (Join-Path $tools 'postgresql-18.7.0\bin'),
        (Join-Path $tools 'mediamtx-1.21.4'),
        (Join-Path $tools 'ffmpeg-n9.0.2-39-lgpl-shared\bin'),
        (Join-Path $tools 'caddy-2.11.9')
    )
    $existing = $env:PATH -split ';' | Where-Object { $_ -and ($bins -notcontains $_) }
    $env:PATH = (($bins | Where-Object { Test-Path $_ }) + $existing) -join ';'
}

function Get-AivRoot { return $script:AivRoot }
