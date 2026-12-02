"""Edge Connector and simulator tests.

Unit tests run anywhere on Windows. Tests marked heavy (MediaMTX, FFmpeg, API process, database) run only when
AIV_EDGE_HEAVY=1, which the heavy runner sets:
  powershell -File scripts/aiv.ps1 heavy -Label edge -- .local/.venv/Scripts/python.exe -m pytest tests/edge -q
(set AIV_EDGE_HEAVY=1 in the calling environment).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT / "edge-connector" / "src", ROOT / "simulators" / "src", ROOT / "contracts" / "src", ROOT / "backend" / "src",
          Path(__file__).parent):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

HEAVY = os.environ.get("AIV_EDGE_HEAVY") == "1"


def pytest_configure(config):
    config.addinivalue_line("markers", "heavy: needs MediaMTX/FFmpeg/API/database; run under the heavy lock with AIV_EDGE_HEAVY=1")


def pytest_collection_modifyitems(config, items):
    if HEAVY:
        return
    skip = pytest.mark.skip(reason="heavy test: run under scripts/aiv.ps1 heavy with AIV_EDGE_HEAVY=1")
    for item in items:
        if "heavy" in item.keywords:
            item.add_marker(skip)


@pytest.fixture()
def data_dir(tmp_path):
    from aivision_edge.config import DataDir
    return DataDir(tmp_path / "edge").ensure()


@pytest.fixture(autouse=True)
def _clean_redaction_registry():
    from aivision_edge import redact
    saved = set(redact._known)
    yield
    redact._known.clear()
    redact._known.update(saved)
