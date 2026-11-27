"""Repository tests for Phase 0 (GOV-02, GOV-03 subset, T-SCL-55 core subset)."""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "acceptance"))
from max_status import cap  # noqa: E402

APPROVED = "7ef947b"


def git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(ROOT), *args], check=True, capture_output=True, text=True).stdout


def tracked_files() -> list[Path]:
    return [ROOT / p for p in git("ls-files").splitlines()]


# --- documents (T-SCL-55, 8-file core subset in G0-core)
CORE_DOCS = ["README.md", "PROJECT_STATUS.md", "CHANGELOG.md", "docs/MASTER_ARCHITECTURE.md", "docs/DEVELOPMENT_ROADMAP.md",
             "docs/DECISIONS_LOG.md", "docs/RISK_AND_COMPATIBILITY_REGISTER.md", "docs/delivery/WORKPACKAGES.md"]


@pytest.mark.parametrize("rel", CORE_DOCS)
def test_core_document_present_and_honest(rel: str) -> None:
    text = (ROOT / rel).read_text(encoding="utf-8")
    assert len(text) > 500, rel
    if rel.startswith("docs/") and rel != "docs/DECISIONS_LOG.md":
        assert "Status: DESIGN" in text[:600], f"{rel} lacks the design status header"


@pytest.mark.parametrize("rel", ["docs/delivery/gates.yaml", "docs/delivery/GAP_MATRIX.md", "docs/delivery/REVIEW_LOG.md",
                                 "docs/delivery/ACCEPTANCE_MATRIX.md", "docs/delivery/OWNER_DECISIONS.md"])
def test_delivery_files_present(rel: str) -> None:
    assert (ROOT / rel).stat().st_size > 1000


def test_decision_log_has_all_239() -> None:
    ids = set(re.findall(r"\*\*(D-\d{3}) ", (ROOT / "docs/DECISIONS_LOG.md").read_text(encoding="utf-8")))
    assert ids == {f"D-{i:03d}" for i in range(1, 240)}


# --- gates.yaml consistency with the design source
def test_gates_cover_every_operation_and_row() -> None:
    bp = json.loads((ROOT / "docs/delivery/design/blueprint.json").read_text(encoding="utf-8"))
    gates = (ROOT / "docs/delivery/gates.yaml").read_text(encoding="utf-8")
    ops = [f"{e['method']} {e['path']}" for e in bp["collections"]["endpoints"]]
    rows = [m["id"] for m in bp["collections"]["matrix"]]
    assert len(ops) == 341 and len(rows) == 157
    assert all(json.dumps(o) in gates for o in ops)
    assert all(json.dumps(r) in gates for r in rows)
    assert 'rows_without_gate: []' in gates


def test_gap_matrix_complete_and_no_dead_names() -> None:
    text = (ROOT / "docs/delivery/GAP_MATRIX.md").read_text(encoding="utf-8")
    assert len(re.findall(r"^#### ", text, re.M)) == 273
    for dead in ("ViewerRevocation", "M1-01", "purge_hold_reason"):
        for m in re.finditer(re.escape(dead), text):
            ctx = text[max(0, m.start() - 80): m.end() + 40]
            assert re.search(r"renamed|no |dropped|retired|alias|replac", ctx, re.I), f"dead name {dead}: {ctx!r}"


# --- workspace layout: unique import names
def test_workspace_members_have_unique_import_names() -> None:
    root = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    members = root["tool"]["uv"]["workspace"]["members"]
    mods = []
    for m in members:
        meta = tomllib.loads((ROOT / m / "pyproject.toml").read_text(encoding="utf-8"))
        assert meta["project"]["dependencies"] == [], f"{m} must not declare dependencies in Phase 0"
        pkgs = [p.name for p in (ROOT / m / "src").iterdir() if p.is_dir()]
        assert len(pkgs) == 1 and pkgs[0].startswith("aivision_"), (m, pkgs)
        mods.append(pkgs[0])
    assert len(mods) == len(set(mods)) == 6
    assert "app" not in mods


# --- locks: unchanged since owner approval, exact counts, av excluded
def test_lock_files_identical_to_approved_commit() -> None:
    r = subprocess.run(["git", "-C", str(ROOT), "diff", "--quiet", APPROVED, "--", "scripts/toolchain.lock.json", "scripts/locks"])
    assert r.returncode == 0, "lock files changed after owner approval"


def test_lock_counts() -> None:
    tl = json.loads((ROOT / "scripts/toolchain.lock.json").read_text(encoding="utf-8"))
    assert len(tl["tools"]) == 7 and all(re.fullmatch(r"[0-9a-f]{64}", t["sha256"]) for t in tl["tools"])
    pins = re.findall(r"^([A-Za-z0-9_.\-]+)==(\S+) \\\n\s+--hash=sha256:([0-9a-f]{64})", (ROOT / "scripts/locks/phase0-python.lock.txt").read_text(encoding="utf-8"), re.M)
    assert len(pins) == 31 and "av" not in {p[0] for p in pins}
    exp = json.loads((ROOT / "scripts/locks/phase0-npm-expected.json").read_text(encoding="utf-8"))
    assert exp["packages_count"] == len(exp["packages"]) == 50


def test_installed_python_set_equals_lock() -> None:
    import importlib.metadata as md
    pins = {(n.lower().replace("_", "-"), v) for n, v, _ in re.findall(r"^([A-Za-z0-9_.\-]+)==(\S+) \\\n\s+--hash=sha256:([0-9a-f]{64})",
                                                                       (ROOT / "scripts/locks/phase0-python.lock.txt").read_text(encoding="utf-8"), re.M)}
    have = {(d.metadata["Name"].lower().replace("_", "-"), d.version) for d in md.distributions()}
    assert have == pins, f"extra {have - pins}, missing {pins - have}"


# --- secret scan over tracked files
SECRET_PATTERNS = [r"-----BEGIN (RSA |EC |OPENSSH |)PRIVATE KEY-----", r"AKIA[0-9A-Z]{16}", r"ghp_[A-Za-z0-9]{30,}", r"github_pat_[A-Za-z0-9_]{40,}",
                   r"xox[baprs]-[A-Za-z0-9-]{10,}", r"rtsps?://[^/\s:@]+:[^/\s@]+@", r"(?i)password\s*=\s*['\"][^'\"]{6,}['\"]"]


PLACEHOLDER_PASSWORDS = {"ticket", "token", "pass", "password", "p%40ss", "secret", "xxx", "changeme"}


def test_no_secrets_in_tracked_files() -> None:
    hits = []
    for f in tracked_files():
        if f.suffix.lower() in {".png", ".woff2", ".onnx", ".zip"} or not f.is_file():
            continue
        text = f.read_text(encoding="utf-8", errors="ignore")
        for p in SECRET_PATTERNS:
            for m in re.finditer(p, text):
                ctx = text[max(0, m.start() - 60): m.end() + 20]
                if re.search(r"(?i)example|placeholder|pattern|never log|<redacted>|user:pass", ctx):
                    continue
                cred = re.match(r"rtsps?://([^/\s:@]+):([^/\s@]+)@", m.group(0))
                if cred and (cred.group(2).lower() in PLACEHOLDER_PASSWORDS or re.search(r"[…<>{}*$]", cred.group(2))
                             or re.search(r"(?i)not-the-password|wrong|invalid|bad-?pass", cred.group(2))):
                    continue  # documented placeholder such as rtsp://pub:ticket@ or rtsp://edgeread:…@
                hits.append(f"{f.relative_to(ROOT)}: {m.group(0)[:30]}")
    assert not hits, hits


def test_local_and_tools_are_git_ignored() -> None:
    ignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert ".tools/" in ignore and ".local/" in ignore
    assert not [p for p in git("ls-files").splitlines() if p.startswith((".tools/", ".local/"))]


# --- status cap (D-238)
def test_status_cap() -> None:
    assert cap("PASS-REAL", simulated=["mock NVR"]) == "PASS-SIMULATED"
    assert cap("PASS-REAL") == "PASS-LOCAL"
    assert cap("PASS-REAL", operator_run_json={"device": "x", "firmware": "y", "network": "z", "date": "d"}) == "PASS-REAL"
    assert cap("PASS-LOCAL", simulated=["clip"]) == "PASS-SIMULATED"
    assert cap("FAIL", simulated=["x"]) == "FAIL"
    with pytest.raises(PermissionError):
        cap("PASS-LOCAL", level="L4")


def test_evidence_statuses_respect_cap() -> None:
    for f in (ROOT / "docs/evidence").rglob("*.json"):
        doc = json.loads(f.read_text(encoding="utf-8-sig"))
        st = doc.get("status")
        if not isinstance(st, str):
            continue
        level = doc.get("level", "L1")
        assert not str(level).startswith("L4"), f
        if doc.get("simulated"):
            assert st not in ("PASS-LOCAL", "PASS-REAL"), f"{f}: simulated run claims {st}"
        if st == "PASS-REAL":
            assert doc.get("operator_run_json"), f


# --- close-out checks (Phase 0 review, 2026-11-27)
def _text_files() -> list[Path]:
    return [f for f in tracked_files() if f.is_file() and f.suffix.lower() not in {".png", ".woff2", ".onnx", ".zip"}]


def test_no_user_profile_paths_or_account_name() -> None:
    """Evidence and docs must not carry the Windows account name or a user-profile path (privacy, review R8-16)."""
    import getpass
    name = getpass.getuser().lower()
    hits = []
    for f in _text_files():
        text = f.read_text(encoding="utf-8", errors="ignore")
        low = text.lower()
        if re.search(r"(?i)c:[\\/]+users[\\/]+(?!public\b|default\b|<)[a-z0-9._-]+", text):
            hits.append(f"{f.relative_to(ROOT)}: user-profile path")
        if len(name) >= 3 and re.search(rf"(?<![a-z0-9]){re.escape(name)}(?![a-z0-9])", low):
            hits.append(f"{f.relative_to(ROOT)}: account name")
    assert not hits, hits


@pytest.mark.parametrize("rel", ["PROJECT_STATUS.md", "CHANGELOG.md"])
def test_status_files_have_status_header(rel: str) -> None:
    assert re.search(r"^> \*\*Status: ", (ROOT / rel).read_text(encoding="utf-8")[:400], re.M), rel


def test_project_status_matches_row_evidence() -> None:
    """The PROJECT_STATUS acceptance table must not claim more than the row evidence (GOV-02, review R8-02)."""
    status = (ROOT / "PROJECT_STATUS.md").read_text(encoding="utf-8")
    assert "no test has been run" not in status.lower() and "p0 not started" not in status.lower()
    for row in ("GOV-01", "GOV-02", "GOV-04"):
        ev = json.loads((ROOT / "docs" / "evidence" / row / "result.json").read_text(encoding="utf-8"))
        line = next(ln for ln in status.splitlines() if ln.startswith(f"| {row} |"))
        current = line.split("|")[6].strip()
        assert current.startswith(ev["status"]), f"{row}: PROJECT_STATUS says {current!r}, evidence says {ev['status']}"


PHASE_REPORT_HEADINGS = ["Implemented", "Files", "Database", "APIs", "Frontend", "Edge", "Media", "AI", "Tests run", "Test results",
                         "Gates", "Known issues", "Hardware needs", "Cloud needs", "Next"]


def test_phase0_report_has_15_headings() -> None:
    text = (ROOT / "docs" / "phases" / "phase-0.md").read_text(encoding="utf-8")
    heads = re.findall(r"^## \d+\. (.+)$", text, re.M)
    assert [h.split(" (")[0] for h in heads] == PHASE_REPORT_HEADINGS, heads


def test_spike_evidence_fallbacks_and_amendments() -> None:
    """A FAIL spike names its fallback ADR; every amendment records who changed what (review R8-04, R8-18)."""
    owner = (ROOT / "docs" / "delivery" / "OWNER_DECISIONS.md").read_text(encoding="utf-8")
    for f in (ROOT / "docs" / "evidence" / "spikes").glob("P0-*.json"):
        doc = json.loads(f.read_text(encoding="utf-8-sig"))
        if doc["status"] in ("FAIL", "FALLBACK-ADR"):
            assert doc.get("fallback_adr") and (ROOT / doc["fallback_adr"]).exists(), f
        if doc["status"] == "FALLBACK-ADR":  # only an owner-accepted fallback lets a failed proof count (G0 rule)
            dec = doc.get("fallback_decision")
            assert dec and re.fullmatch(r"C-\d+", dec), f"{f}: FALLBACK-ADR needs the accepting decision id"
            row = next(ln for ln in owner.splitlines() if ln.startswith(f"| {dec} |"))
            assert "Accepted by the owner" in row, f"{f}: {dec} is not accepted in OWNER_DECISIONS section 0"
            adr = (ROOT / doc["fallback_adr"]).read_text(encoding="utf-8")
            assert re.search(rf"Accepted by the owner on \d{{4}}-\d{{2}}-\d{{2}}, decision {dec}\b", adr), f"{f}: {doc['fallback_adr']} does not record {dec}"
            assert any(not p["pass"] for p in doc["proofs"]), f"{f}: FALLBACK-ADR without a failed proof"
        for a in doc.get("amendments", []):
            assert a.get("date") and a.get("by") and a.get("reason"), (f, a)


def test_gov01_follows_spike_evidence() -> None:
    """GOV-01 may not claim more than the spikes: PASS-* only if every spike passed or has an accepted fallback (R8-04)."""
    statuses = [json.loads(f.read_text(encoding="utf-8-sig"))["status"] for f in (ROOT / "docs" / "evidence" / "spikes").glob("P0-*.json")]
    gov01 = json.loads((ROOT / "docs" / "evidence" / "GOV-01" / "result.json").read_text(encoding="utf-8"))["status"]
    closed = {"PASS-SIMULATED", "PASS-LOCAL", "PASS-REAL", "FALLBACK-ADR"}
    assert len(statuses) == 9
    if all(s in closed for s in statuses):
        assert gov01 == cap("PASS-LOCAL", simulated=["mock recorder"]), gov01
    else:
        assert gov01 in ("PARTIAL", "FAIL"), f"GOV-01 {gov01} while a spike is open: {statuses}"


def test_row_evidence_history_and_gate_status() -> None:
    """A row's 'previous' must match the record it replaced at the p0-closeout tag; per-gate values must respect the cap."""
    import max_status
    for rid in ("GOV-01", "GOV-02", "GOV-04"):
        doc = json.loads((ROOT / "docs" / "evidence" / rid / "result.json").read_text(encoding="utf-8"))
        prev = doc.get("previous")
        if prev:
            old = json.loads(git("show", f"p0-closeout:docs/evidence/{rid}/result.json"))
            assert prev == {"status": old["status"], "commit": old["commit"]}, f"{rid}: previous {prev} != record at p0-closeout"
        for gate, value in (doc.get("gate_status") or {}).items():
            assert value in max_status.ALLOWED, (rid, gate, value)
            assert cap(value, simulated=doc.get("simulated")) == value, f"{rid}: {gate} {value} exceeds the cap"
            assert doc.get("gate_status_by"), f"{rid}: gate_status without gate_status_by"
