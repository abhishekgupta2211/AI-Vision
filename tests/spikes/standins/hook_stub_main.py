"""P0-8 agent stand-in: the MediaMTX HTTP auth hook stub (cloud_edge_helpers.AuthHookStub, policy mode) as its own
process on 127.0.0.1:8020, so that the footprint table shows the media-agent's slot as a separate component.

Run: python hook_stub_main.py --allow <rules.json> --log <hook.log> --stats <stats.json> --stop-file <path>
rules.json (git-ignored .local): [{"user", "password", "actions": [...], "path": "<regex>"}]. Stops when --stop-file
exists and then writes request counts (by action, protocol, user, path and HTTP answer; never passwords) to --stats.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cloud_edge_helpers as ce  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--allow", required=True)
    ap.add_argument("--log", required=True)
    ap.add_argument("--stats", required=True)
    ap.add_argument("--stop-file", required=True)
    a = ap.parse_args()
    stub = ce.AuthHookStub(allow=json.loads(Path(a.allow).read_text(encoding="utf-8")), log_path=Path(a.log))
    stub.start()
    t0 = time.monotonic()
    try:
        while not Path(a.stop_file).exists():
            time.sleep(0.5)
    finally:
        recs = list(stub.records)
        stub.stop()
        js = [x for x in recs if isinstance(x.get("json"), dict)]
        stats = {"requests": len(recs), "json_requests": len(js), "uptime_s": round(time.monotonic() - t0, 1),
                 "by_action_protocol_answer": dict(Counter(f"{x['json'].get('action')}:{x['json'].get('protocol')}:"
                                                           f"{(x.get('response') or {}).get('status')}" for x in js)),
                 "by_user_path": dict(Counter(f"{x['json'].get('user') or '(anonymous)'}@{x['json'].get('path')}" for x in js)),
                 "answers": dict(Counter(str((x.get("response") or {}).get("status")) for x in recs)),
                 "first_utc": recs[0]["utc"] if recs else None, "last_utc": recs[-1]["utc"] if recs else None}
        Path(a.stats).write_text(json.dumps(stats, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
