"""Unit checks of the web app's pure helpers, without a browser or a server.

web_units/lib_checks.mjs runs the TypeScript sources of frontend/apps/web/lib directly with the installed Node
(type stripping): safeNext (the login next= target never leaves the site, whatever dot segments, encodings,
backslashes or control characters it holds), whepResourceUrl (the view ticket is only sent to the WHEP endpoint's own
origin), lib/clock.ts (server time from the API's Date header), lib/events.ts (the events list refresh never leaves a
gap or a stale row, the exact paging cursor, microsecond ordering), the request timeout of background polls, and
lib/zone.ts (crossing edges refused as the backend does, "Add point" always gives a valid zone). No stack is needed, so
this also runs on its own:
  .local\\.venv\\Scripts\\python.exe -m pytest tests\\e2e\\test_web_units.py -q
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
LIB = ROOT / "frontend" / "apps" / "web" / "lib"
CHECKS = Path(__file__).resolve().parent / "web_units" / "lib_checks.mjs"


def test_lib_helpers():
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not on PATH")
    done = subprocess.run([node, str(CHECKS), LIB.as_posix()], cwd=str(CHECKS.parent), stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, encoding="utf-8", timeout=60)
    lines = done.stdout.splitlines()
    failures = [line for line in lines if line.startswith("FAIL")]
    assert done.returncode == 0 and not failures and lines and lines[-1] == "ALL OK", (
        done.returncode, failures or lines[-5:], done.stderr[-2000:])
    assert sum(line.startswith("ok") for line in lines) >= 70, len(lines)
