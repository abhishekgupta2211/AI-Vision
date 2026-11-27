"""Fill Size, Heavy min and P0 states in docs/delivery/WORKPACKAGES.md and write the per-gate sums (close-out 2026-11-27).

All P1-P11b values are estimates [E] for the owner's time-box check (open item 'Core scope time box'); P0 heavy minutes are
measured from .local/runs (heavy-lock run records). Size bands in agent-hours including tests: S <= 4, M 4-12, L 12-24, XL 24-48.
Run: .local\\.venv\\Scripts\\python.exe -I scripts\\py\\fill_wp_sizes.py   (idempotent; rewrites only the Size/Heavy/State cells)
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WP = ROOT / "docs" / "delivery" / "WORKPACKAGES.md"

# wp: (size, hours, heavy_min, state)  -- P0 heavy minutes measured (M), everything else estimated (E)
EST = {
    "0.0": ("M", 10, 2, "done"), "0.1": ("M", 8, 1, "done"), "0.2": ("L", 20, 0, "done"),
    "0.3": ("XL", 30, 120, "review"), "0.4": ("S", 4, 4, "done"), "0.5": ("M", 6, 0, "review"),
    "1.0": ("L", 16, 5, "todo"), "1.1": ("XL", 32, 30, "todo"), "1.2": ("L", 20, 25, "todo"), "1.3": ("M", 10, 10, "todo"),
    "1.4": ("M", 10, 5, "todo"), "1.5": ("M", 10, 10, "todo"),
    "2.1": ("XL", 32, 25, "todo"), "2.2": ("XL", 28, 20, "todo"), "2.3": ("L", 20, 30, "todo"), "2.4": ("L", 16, 30, "todo"),
    "2.5": ("XL", 30, 30, "todo"),
    "3.1": ("XL", 28, 20, "todo"), "3.2": ("XL", 32, 15, "todo"), "3.3": ("L", 20, 15, "todo"), "3.4": ("XL", 28, 20, "todo"),
    "3.5": ("L", 20, 25, "todo"), "3.6": ("M", 10, 30, "todo"), "3.7": ("L", 14, 15, "todo"),
    "4.0": ("XL", 32, 120, "todo"), "4.1": ("L", 24, 20, "todo"), "4.2": ("XL", 28, 25, "todo"), "4.3": ("L", 20, 30, "todo"),
    "4.4": ("XL", 28, 40, "todo"), "4.5": ("L", 16, 90, "todo"), "4.6": ("L", 20, 40, "todo"), "4.7": ("L", 20, 20, "todo"),
    "4.8": ("L", 16, 60, "todo"),
    "5.1": ("L", 20, 20, "todo"), "5.2": ("L", 16, 25, "todo"), "5.3": ("L", 16, 20, "todo"), "5.4": ("XL", 32, 20, "todo"),
    "5.5": ("XL", 28, 20, "todo"), "5.6": ("XL", 28, 25, "todo"), "5.7": ("XL", 30, 35, "todo"),
    "6.0": ("M", 12, 5, "todo"), "6.1": ("L", 24, 20, "todo"), "6.2": ("L", 20, 60, "todo"), "6.3": ("XL", 28, 20, "todo"),
    "6.4": ("XL", 36, 60, "todo"), "6.5": ("XL", 28, 30, "todo"), "6.5b": ("L", 20, 60, "todo"), "6.6": ("M", 12, 90, "todo"),
    "6.7": ("XL", 28, 60, "todo"), "6.8": ("L", 20, 20, "todo"), "6.9": ("L", 20, 25, "todo"),
    "7.1": ("L", 20, 20, "todo"), "7.2": ("L", 16, 25, "todo"), "7.3": ("M", 12, 120, "todo"), "7.4": ("XL", 30, 25, "todo"),
    "7.5": ("XL", 32, 90, "todo"), "7.6": ("XL", 32, 25, "todo"), "7.7": ("XL", 32, 20, "todo"), "7.8": ("XL", 32, 40, "todo"),
    "8.0": ("L", 16, 180, "todo"), "8.1": ("XL", 40, 30, "todo"), "8.2": ("XL", 36, 40, "todo"), "8.3": ("XL", 40, 40, "todo"),
    "8.4": ("XL", 40, 240, "todo"), "8.5": ("XL", 36, 40, "todo"), "8.6": ("XL", 32, 60, "todo"), "8.7": ("L", 16, 30, "todo"),
    "9.0": ("M", 10, 60, "todo"), "9.1": ("XL", 40, 240, "todo"), "9.2": ("XL", 48, 240, "todo"),
    "10.1": ("XL", 48, 120, "todo"), "10.2": ("XL", 40, 30, "todo"), "10.3": ("XL", 48, 120, "todo"),
    "11.1a": ("XL", 48, 60, "todo"), "11.1b": ("XL", 48, 120, "todo"),
}

ROW = re.compile(r"^\| (?P<wp>[0-9]+\.[0-9]+[ab]?) \| (?P<phase>[^|]+) \| (?P<cls>[^|]+) \| (?P<state>[^|]+) \| (?P<size>[^|]+) \| (?P<heavy>[^|]+) \| (?P<crit>[yn]) \|")
SUMS_START, SUMS_END = "<!-- wp-sums:start -->", "<!-- wp-sums:end -->"


def main() -> int:
    text = WP.read_text(encoding="utf-8")
    out, seen, rows = [], set(), []
    for line in text.split("\n"):
        m = ROW.match(line)
        if m and m["wp"] in EST:
            size, hours, heavy, state = EST[m["wp"]]
            tag = "M" if m["wp"].startswith("0.") else "E"
            old = line[: m.end()]
            new = (f"| {m['wp']} | {m['phase'].strip()} | {m['cls'].strip()} | {state} | {size} {hours}h [E] | {heavy} [{tag}] | {m['crit']} |")
            line = new + line[m.end():]
            seen.add(m["wp"])
            rows.append((m["wp"], m["phase"].strip(), m["cls"].strip(), hours, heavy))
        out.append(line)
    missing = set(EST) - seen
    if missing:
        print("rows not found:", sorted(missing))
        return 1
    gates: dict[str, list[int]] = {}
    for wp, phase, cls, hours, heavy in rows:
        p = "P" + wp.split(".")[0] if not wp.startswith("11") else ("P11a" if wp.endswith("a") else "P11b")
        g = f"{p} {cls}" if cls in ("core", "full") else f"{p} (later phase)"
        gates.setdefault(g, [0, 0])
        gates[g][0] += hours
        gates[g][1] += heavy
    core = [g for g in gates if g.endswith("core") and g.split()[0] in {f"P{i}" for i in range(0, 8)}]
    total_core = [sum(gates[g][0] for g in core), sum(gates[g][1] for g in core)]
    table = [SUMS_START, "", "### Per-gate sums (close-out 2026-11-27; estimates [E] except measured P0 heavy minutes)", "",
             "| Gate class | Agent-hours [E] | Heavy-lock minutes |", "|---|---|---|"]
    for g in sorted(gates, key=lambda s: (int(re.sub(r"\D", "", s.split()[0]) or 0), s)):
        table.append(f"| {g} | {gates[g][0]} | {gates[g][1]} |")
    table += ["", f"**G0-core..G7-core (M1-SIM path): about {total_core[0]} agent-hours and {total_core[1]} heavy-lock minutes [E].** "
              "This is the input for the owner's time-box check (open item 'Core scope time box'); cuts follow the stated order and "
              "never touch the safety list.", "", SUMS_END]
    body = "\n".join(out)
    if SUMS_START in body:
        body = body[: body.index(SUMS_START)] + "\n".join(table) + body[body.index(SUMS_END) + len(SUMS_END):]
    else:
        body = body.rstrip("\n") + "\n\n" + "\n".join(table) + "\n"
    body = body.replace("Size (S/M/L hours), heavy minutes and the time-box check are filled in during Phase 0 before P1 starts (open item: core scope time box).",
                        "Size and heavy minutes were filled at the Phase 0 close-out (2026-11-27). Size bands, in agent-hours including tests: "
                        "S <= 4, M 4-12, L 12-24, XL 24-48. Every value is an estimate [E] except P0 heavy minutes, which are measured [M] "
                        "from the heavy-lock run records. The time-box check itself is the owner's (open item: core scope time box).")
    WP.write_text(body, encoding="utf-8")
    print("\n".join(table))
    return 0


if __name__ == "__main__":
    sys.exit(main())
