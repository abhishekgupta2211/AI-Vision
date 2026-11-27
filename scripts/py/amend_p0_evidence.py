"""Phase 0 close-out amendments to committed evidence (review wf_7a3eaaf6-41f, 2026-11-27).

Every change made here is recorded inside the amended file under "amendments" (date, script, reason, fields), so
post-run edits are visible and reproducible. No measured number is changed. The default mode only lowers statuses, through
tests/acceptance/max_status.py, when a stand-in is now declared in simulated[]. --owner-acceptance raises statuses, and only on
the recorded owner decisions C-1 to C-3 (docs/delivery/APPROVALS.md A-4): P0-3a and P0-6 FAIL -> FALLBACK-ADR (proofs unchanged),
GOV-01 derived from the spike statuses, GOV-04 accepted at PASS-SIMULATED.

Run: .local\\.venv\\Scripts\\python.exe -I scripts\\py\\amend_p0_evidence.py   (idempotent: an amendment id is applied once)
     ... amend_p0_evidence.py --owner-acceptance   records the owner's acceptance of decisions C-1, C-2, C-3 (2026-11-27)
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "acceptance"))
from max_status import cap  # noqa: E402

DATE = "2026-11-27"
SCRIPT = "scripts/py/amend_p0_evidence.py"
EV = ROOT / "docs" / "evidence"
RUNS = ROOT / ".local" / "runs"


def load(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8-sig"))


def save(p: Path, d: dict) -> None:
    p.write_text(json.dumps(d, indent=2) + "\n", encoding="utf-8")


def run_record(name: str) -> dict:
    p = RUNS / name
    if not p.exists():
        return {}
    r = load(p)
    keep = ("label", "status", "exit_code", "duration_s", "lock_wait_s", "peak_tree_private_mb", "peak_tree_working_set_mb",
            "min_available_mb", "max_commit_pct", "started_utc", "ended_utc")
    return {k: r.get(k) for k in keep if k in r}


def amend(path: Path, aid: str, reason: str, fn) -> None:
    d = load(path)
    done = {a.get("id") for a in d.get("amendments", [])}
    if aid in done:
        print(f"skip {aid} ({path.relative_to(ROOT)})")
        return
    before = d.get("status")
    fields = fn(d) or []
    if "simulated" in d and isinstance(d.get("status"), str) and d["status"].startswith("PASS"):
        d["status"] = cap(d["status"], level=d.get("level", "L1"), simulated=d.get("simulated"))
    d.setdefault("amendments", []).append({"id": aid, "date": DATE, "by": SCRIPT, "reason": reason, "fields": fields,
                                           "status_before": before, "status_after": d.get("status")})
    save(path, d)
    print(f"done {aid}: {path.relative_to(ROOT)} {before} -> {d.get('status')}")


FIREWALL = {
    "what": "Windows Firewall holds two inbound Block rules (TCP and UDP, Public profile, action Block, created as 'Query User' rules) "
            "for D:\\AI Vision\\.tools\\mediamtx-1.21.4\\mediamtx.exe",
    "created_utc": "2026-11-27T04:52:50Z (Windows Firewall event 2097), during the P0-3a run",
    "cause": "the 1.21.4 native forward binds four UDP sockets on 0.0.0.0 and :: before it falls back to TCP (ADR 0004)",
    "before_after": "audit snapshot post-npm (04:16Z): 809 rules, 0 for the project; phase0-final: 811 rules, 2 for the project",
    "lasting": True,
    "removal": "needs an administrator: Get-NetFirewallApplicationFilter | Where-Object Program -like '*AI Vision*mediamtx.exe' | "
               "Get-NetFirewallRule | Remove-NetFirewallRule (run in an elevated PowerShell). Tracked in docs/external-needs.md.",
}


def p0_1(d: dict) -> list:
    d["env"]["initdb"] = "initdb 18.7 (banner line dropped: it contained the Windows account name)"
    d["resource"] = {"runs": [".local/runs/P0-1-20261126T122549Z.json"], **run_record("P0-1-20261126T122549Z.json"),
                     "earlier_attempts": [{"run": f".local/runs/{n}", **run_record(n)} for n in (
                         "P0-1-20261126T121335Z.json", "P0-1-20261126T122419Z.json", "P0-1-20261126T122456Z.json",
                         "P0-1-20261126T122524Z.json")],
                     "note": "Earlier attempts failed on harness issues fixed before the evidence run (pg_ctl pipes, SET-only GRANT, "
                             "authn schema CREATE, locale provider value, backup grant); see commit d3d9659."}
    return ["env.initdb", "resource"]


def p0_2(d: dict) -> list:
    d["adr"] = "docs/adr/0014-simulators.md"
    d["resource"]["note"] = ("min_available_mb is system-wide. The spike's own process tree stayed flat at about 167-169 MB private. "
                             "Other programs on the PC raised system commit from 47 % to 61 % and pulled available RAM down to 57 MB "
                             "at t=53 s, in two dips of about 4 s each, so the run was correctly not marked PARTIAL (needs > 10 s). "
                             "Every proof passed. An earlier attempt (.local/runs/P0-2-20261127T042815Z.json) is listed for history.")
    d["resource"]["earlier_attempts"] = [{"run": ".local/runs/P0-2-20261127T042815Z.json", **run_record("P0-2-20261127T042815Z.json")}]
    return ["adr", "resource.note", "resource.earlier_attempts"]


def p0_3a(d: dict) -> list:
    d["measurements"]["system_side_effect"] = FIREWALL
    cl = d["measurements"].get("cleanup")
    if isinstance(cl, dict):
        cl["note"] = ("clean refers to processes, ports and temporary files the spike owns. It does not cover the lasting firewall "
                      "change in measurements.system_side_effect, which Windows made outside the spike's control.")
    d["fallback_adr"] = "docs/adr/0004-media-server.md"
    d["g0_rule"] = ("FAIL with a fallback ADR (G0-core: 'pass or have a fallback ADR'). The fallback in ADR 0004 is Proposed and "
                    "needs owner or lead acceptance before GOV-01 can be counted as met.")
    return ["measurements.system_side_effect", "measurements.cleanup.note", "fallback_adr", "g0_rule"]


def p0_3b(d: dict) -> list:
    d["resource"]["note"] = (d["resource"].get("note", "") + " Correction: measurements.playback.edge_resources is the Edge browser "
                             "tree plus the Playwright driver process, not Edge alone.")
    d["measurements"]["first_frame_definition"] = ("first_frame_ms = time from start() to the first decoded frame "
                                                   "(requestVideoFrameCallback); 1569 ms in this run. The 1.56 s in ADR 0004 is the same value.")
    d["measurements"]["scope_note"] = ("WHEP was tested on a path the cloud MediaMTX pulled directly from the mock, not on the "
                                       "edge-forwarded path named in PHASE0_SPIKES. WHEP on the forwarded path (FFmpeg pump) is "
                                       "covered only by P0-8.")
    return ["resource.note", "measurements.first_frame_definition", "measurements.scope_note"]


def p0_5(d: dict) -> list:
    d["simulated"] = ["web app: a 4-route spike app stands in for the product web app"]
    d["resource"] = {"runs": [".local/runs/P0-5-20261127T071548Z.json", ".local/runs/P0-5-20261127T071701Z.json"],
                     "evidence_run": run_record("P0-5-20261127T071701Z.json"), "first_run": run_record("P0-5-20261127T071548Z.json")}
    d["measurements"]["units"] = "MB = 10^6 bytes (psutil private bytes / 1e6), not MiB"
    d["measurements"]["tool_peak_caveat"] = ("biome-check and tsc-noemit ran through cmd.exe and finished in about 0.5 s; the 0.5 s "
                                             "sampler mostly saw only the cmd.exe wrapper, so their 5 MB and 3 MB peaks are not "
                                             "real tool peaks and must not be quoted.")
    return ["simulated", "resource", "measurements.units", "measurements.tool_peak_caveat"]


def p0_6(d: dict) -> list:
    d["measurements"]["firewall_observation"] = {
        "rules_for_project_after_run": 2,
        "note": "No firewall check was built into P0-6. The two rules present afterwards both carry the P0-3a creation time "
                "(04:52:50Z); P0-6 ran 05:37-06:39Z and no third rule appeared, so P0-6 made no new firewall change.",
    }
    d["fallback_adr"] = "docs/adr/0005-edge-pump.md"
    d["g0_rule"] = ("FAIL on one test-condition proof (rtt250 not realised exactly; the link was harsher: one-way p50 137-138 ms). "
                    "ADR 0005 proposes re-measuring rtt250 in WP 4.5 (AC-17 rtt250 case) on the chosen pump, or an owner waiver. "
                    "Until one is accepted, GOV-01 stays PARTIAL.")
    d["measurements"]["sample_size_note"] = "Teardown rates and recovery times are from n=1 run per pump per case."
    return ["measurements.firewall_observation", "fallback_adr", "g0_rule", "measurements.sample_size_note"]


def p0_7(d: dict) -> list:
    d["simulated"] = ["web app: a static index.html + sw.js served by Caddy stands in for next start",
                      "headless Edge stands in for a test window"]
    if not d["verdict"].startswith("FACT RECORDED"):
        d["verdict"] = "FACT RECORDED (PASS means the fact was recorded, not that registration works). " + d["verdict"]
    d["resource"] = {"runs": [".local/runs/P0-7-20261127T084750Z.json"], **run_record("P0-7-20261127T084750Z.json"),
                     "earlier_attempts": [{"run": ".local/runs/P0-7-20261127T084512Z.json", **run_record("P0-7-20261127T084512Z.json")}]}
    return ["simulated", "verdict", "resource"]


DEVIATIONS = [
    "Mock recorder variant: the run used the alwaysAvailableFile mock (one MediaMTX, no FFmpeg source) instead of the spec's "
    "inner MediaMTX + FFmpeg source; the spec variant would add one MediaMTX and one FFmpeg (roughly 70 + 20 MB by the measured "
    "per-component figures), which was not measured.",
    "AI sampling method: the spec-literal AI stand-in (FFmpeg fps=3 filter) failed the frame-age criterion in the full-stack smoke "
    "(.local/runs/P0-8-smoke-20261127T080354Z.json: p95 1.176 s, max 1.866 s). The method was then changed to pipe all 10 fps "
    "and sample 3 fps in Python, and that change turned the FAIL into the PASS. Owner acceptance of the method change is requested.",
    "Background load: the owner's Chrome was open during the run (13 chrome.exe processes, 1,067 MB private at start), so the "
    "available-memory margin was measured under extra load.",
    "Pump: the FFmpeg pump was used on the edge, not the native forward.",
]
PEAK = ("Single peak figure for GOV-04: 1,194.7 MB private = heavy-lock sampler, whole pytest process tree incl. PostgreSQL, whole "
        "run incl. start-up. The 1,125.1 MB (ram.json total.peak_private_mb) is the per-sample sum over named components inside "
        "the 600 s window; the 1,174.2 MB series point is a start-up transient before the window.")


def p0_8(d: dict) -> list:
    d["deviations"] = DEVIATIONS
    d["measurements"]["peak_definition"] = PEAK
    d.setdefault("amendments", []).append({"id": "P0-8-handpatch-2026-11-27", "date": DATE, "by": "one-off script (not committed)",
                                           "reason": "recorded retroactively: after the run a one-off script added the notes paragraph "
                                                     "on timestamp noise and contention, and set adr to docs/adr/0007-ai-runtime.md",
                                           "fields": ["notes", "adr"]})
    return ["deviations", "measurements.peak_definition"]


def ram(d: dict) -> list:
    d["deviations"] = DEVIATIONS
    d["peak_definition"] = PEAK
    d["verdict"] = (d["verdict"] + " Deviations from the spec (see deviations): lighter mock variant, AI sampling method changed after "
                    "the spec-literal variant failed in smoke, Chrome open, FFmpeg pump. The capped status is PASS-SIMULATED, so "
                    "'GOV-04 met' holds only if the owner accepts PASS-SIMULATED for this G0-core row.")
    d.setdefault("amendments", []).append({"id": "ram-handpatch-2026-11-27", "date": DATE, "by": "one-off script (not committed)",
                                           "reason": "recorded retroactively: adr set to docs/adr/0007-ai-runtime.md after the run",
                                           "fields": ["adr"]})
    return ["deviations", "peak_definition", "verdict"]


def guard(d: dict) -> list:
    d["simulated"] = ["injected memory, commit and disk readings (AIV_TEST_MODE) for the refusal, warning and PARTIAL cases"]
    d["note"] = ("Lock, exit-code passthrough, run-record and sampling cases run real processes; the guard decisions use injected "
                 "readings. The real 480 s lock wait (exit 75) is in guard-tests-full480.json.")
    return ["simulated", "note"]


# --- Owner acceptance of the Phase 0 close-out decisions C-1, C-2, C-3 (2026-11-27, docs/delivery/APPROVALS.md A-4)
ACCEPTED = "Owner accepted on 2026-11-27 (docs/delivery/OWNER_DECISIONS.md section 0, docs/delivery/APPROVALS.md A-4)"


def p0_3a_accept(d: dict) -> list:
    d["status"] = "FALLBACK-ADR"
    d["g0_rule"] = ("FALLBACK-ADR: the one failed proof (native forward not TCP-only) is covered by the fallback in ADR 0004, which the "
                    f"owner accepted (decision C-1). {ACCEPTED}. Proofs are unchanged: 12 of 13 pass.")
    return ["status", "g0_rule"]


def p0_6_accept(d: dict) -> list:
    d["status"] = "FALLBACK-ADR"
    d["g0_rule"] = ("FALLBACK-ADR: the one failed proof (rtt250 not realised exactly; one-way p50 137-138 ms against 125 +- 10 ms) is "
                    "covered by the fallback in ADR 0005, which the owner accepted (decision C-2): the exact rtt250 case is re-measured "
                    "in WP 4.5 (AC-17) after the WP 3.3 fault proxy realises 125 +- 10 ms under in-order release. "
                    f"{ACCEPTED}. Proofs are unchanged: 13 of 14 pass.")
    return ["status", "g0_rule"]


def gov04_accept(d: dict) -> list:
    d["owner_acceptance"] = (f"{ACCEPTED}: decision C-3, PASS-SIMULATED with the four recorded deviations satisfies the G0-core GOV-04 row.")
    return ["owner_acceptance"]


def p0_3a_decision(d: dict) -> list:
    d["fallback_decision"] = "C-1"
    return ["fallback_decision"]


def p0_6_decision(d: dict) -> list:
    d["fallback_decision"] = "C-2"
    return ["fallback_decision"]


def ram_verdict_accept(d: dict) -> list:
    d["verdict"] = d["verdict"] + " The owner accepted PASS-SIMULATED for this row on 2026-11-27 (decision C-3, APPROVALS A-4)."
    return ["verdict"]


SPIKES_FOR_GOV01 = ["P0-1", "P0-2", "P0-3a", "P0-3b", "P0-4", "P0-5", "P0-6", "P0-7", "P0-8"]
CLOSED_SPIKE_STATUSES = {"PASS-SIMULATED", "PASS-LOCAL", "PASS-REAL", "FALLBACK-ADR"}
COMMIT_REF = "phase-0-core (annotated local tag on the commit that records the owner acceptance)"


def gov01_requested() -> tuple[str, str]:
    """GOV-01 is derived from the spike evidence, never set by hand (review R8-04)."""
    statuses = {s: load(EV / "spikes" / f"{s}.json")["status"] for s in SPIKES_FOR_GOV01}
    open_ = {s: st for s, st in statuses.items() if st not in CLOSED_SPIKE_STATUSES}
    summary = ", ".join(f"{s} {st}" for s, st in statuses.items())
    return ("PARTIAL" if open_ else "PASS-SIMULATED"), summary


def rows() -> dict:
    g1, summary = gov01_requested()
    return {
        "GOV-01": {"title": "Spikes close unknowns or select a fallback", "requested": g1,
                   "simulated": ["mock recorder", "loopback network", "synthetic video and frames", "spike web app"],
                   "artefacts": [f"docs/evidence/spikes/{s}.json" for s in SPIKES_FOR_GOV01] + ["docs/adr/0004-media-server.md", "docs/adr/0005-edge-pump.md"],
                   "notes": f"Derived from the spike evidence ({summary}). PASS-SIMULATED only when every spike is PASS-*, records its fact, or "
                            "is FALLBACK-ADR with an owner-accepted fallback (P0-3a: ADR 0004, decision C-1; P0-6: ADR 0005, decision C-2). "
                            f"Capped at PASS-SIMULATED because the spikes use a mock recorder and loopback. {ACCEPTED}."},
        "GOV-02": {"title": "Documents, status words and capacity model are honest and reproducible", "requested": "PARTIAL", "simulated": [],
                   "gate_status": {"G0-core": "PASS-LOCAL", "G0-full": "PARTIAL"},
                   "gate_status_by": "agent assessment at the Phase 0 close-out, checked by tests/repo (not an owner decision)",
                   "artefacts": ["tests/repo/test_repo.py", "tests/repo/test_capacity.py", "docs/phases/phase-0.md", "PROJECT_STATUS.md", "CHANGELOG.md", "README.md"],
                   "notes": "G0-core part met (PASS-LOCAL, no stand-in): the 8 core documents are present, current and tested (status headers, "
                            "PROJECT_STATUS against row evidence, phase report headings, T-SCL-55 8-file subset), and the capacity model is "
                            "reproducible (T-SCL-56). The row status stays PARTIAL only because of the G0-full part: SCALABILITY_PLAN tables "
                            "generated from model.json, price classes, the 5 node budgets and the 30-file T-SCL-55 full set are open."},
        "GOV-04": {"title": "M1 footprint (P0-8, Profile M)", "requested": "PASS-SIMULATED",
                   "simulated": ["mock recorder (alwaysAvailableFile variant)", "loopback node", "AI stand-in at 3 fps", "spike web app"],
                   "artefacts": ["docs/evidence/ram.json", "docs/evidence/spikes/P0-8.json"],
                   "notes": "Frame-age p95 0.629 s (<= 1.0 s) and minimum available 589 MB (>= 300 MB) over 600 s; not PARTIAL. Four deviations "
                            f"are recorded in ram.json. The owner accepted PASS-SIMULATED for this G0-core row (decision C-3). {ACCEPTED}."},
    }


def write_rows() -> None:
    for rid, r in rows().items():
        out = EV / rid / "result.json"
        old = load(out) if out.exists() else {}
        doc = {"id": rid, "title": r["title"], "status": cap(r["requested"], level="L1", simulated=r["simulated"]), "level": "L1",
               "commit": COMMIT_REF, "evaluated": DATE, "simulated": r["simulated"], "artefacts": r["artefacts"], "notes": r["notes"],
               "by": f"Phase 0 owner acceptance ({SCRIPT})"}
        if "gate_status" in r:
            doc["gate_status"] = r["gate_status"]
            doc["gate_status_by"] = r["gate_status_by"]
        same = {k: v for k, v in old.items() if k != "previous"} == doc
        if same:
            print(f"skip row {rid}")
            continue
        doc["previous"] = old.get("previous") if old.get("commit") == COMMIT_REF else {"status": old.get("status"), "commit": old.get("commit")}
        save(out, doc)
        print(f"row {rid}: {old.get('status')} -> {doc['status']}")


def accept() -> int:
    S = EV / "spikes"
    amend(S / "P0-3a.json", "P0-3a-owner-accept", "owner accepted the ADR 0004 fallback (C-1)", p0_3a_accept)
    amend(S / "P0-6.json", "P0-6-owner-accept", "owner accepted the ADR 0005 rtt250 fallback (C-2)", p0_6_accept)
    amend(S / "P0-3a.json", "P0-3a-decision-id", "record which owner decision accepted the fallback (verification review)", p0_3a_decision)
    amend(S / "P0-6.json", "P0-6-decision-id", "record which owner decision accepted the fallback (verification review)", p0_6_decision)
    amend(EV / "ram.json", "ram-owner-accept", "owner accepted GOV-04 at PASS-SIMULATED (C-3)", gov04_accept)
    amend(EV / "ram.json", "ram-owner-accept-verdict", "verdict no longer conditional after C-3 (verification review)", ram_verdict_accept)
    amend(S / "P0-8.json", "P0-8-owner-accept", "owner accepted GOV-04 at PASS-SIMULATED (C-3)", gov04_accept)
    write_rows()
    return 0


def main() -> int:
    if "--owner-acceptance" in sys.argv:
        return accept()
    S = EV / "spikes"
    amend(S / "P0-1.json", "P0-1-closeout", "remove the Windows account name; link the heavy-lock run record and earlier attempts", p0_1)
    amend(S / "P0-2.json", "P0-2-closeout", "correct the RAM-dip note, set adr, list the earlier attempt", p0_2)
    amend(S / "P0-3a.json", "P0-3a-closeout", "record the lasting firewall side effect and the fallback ADR", p0_3a)
    amend(S / "P0-3b.json", "P0-3b-closeout", "relabel Edge memory, define first frame once, note the tested path", p0_3b)
    amend(S / "P0-5.json", "P0-5-closeout", "declare the stand-in app (status capped), units, tool-peak caveat, run records", p0_5)
    amend(S / "P0-6.json", "P0-6-closeout", "firewall observation, fallback ADR, n=1 note", p0_6)
    amend(S / "P0-7.json", "P0-7-closeout", "declare the stand-ins (status capped); PASS means fact recorded", p0_7)
    amend(S / "P0-8.json", "P0-8-closeout", "state deviations and one peak definition; record the earlier hand patch", p0_8)
    amend(EV / "ram.json", "ram-closeout", "state deviations and one peak definition in the GOV-04 evidence", ram)
    if not load(EV / "guard" / "guard-tests.json").get("simulated"):  # a fresh Guard.Tests.ps1 run already declares it
        amend(EV / "guard" / "guard-tests.json", "guard-closeout", "injected readings are simulated (status capped)", guard)
    return 0


if __name__ == "__main__":
    sys.exit(main())
