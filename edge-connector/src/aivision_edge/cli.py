"""Command line: python -m aivision_edge [--instance NAME | --data-dir DIR] <command>

  pair --api URL --code CODE --name NAME     pair this install with a site (prints the 6-digit match code)
  recorder add --host IP --port N --user U --password-stdin --adapter generic_rtsp|mock [--paths P ...] [--name N]
  recorder list                              recorders held by this install (no secrets)
  run                                        the agent loop (heartbeat, desired state, recorder health)
  status [--json]                            pairing, recorders and last agent snapshot
  unpair [--wipe-recorders]                  erase the device secret (and optionally recorder credentials) locally

Exit codes: 0 ok, 1 unexpected error, 2 usage or state error, 3 device revoked, 4 pairing not completed,
5 recorder authentication failed, 6 recorder attempt blocked by the canary rule, 7 recorder unreachable or refused,
8 cloud unreachable.
"""
from __future__ import annotations

import argparse
import getpass
import json
import logging
import sys
from pathlib import Path

from aivision_edge import __version__, logs
from aivision_edge.config import AgentLock, ConfigError, DataDir, read_json, resolve_data_dir
from aivision_edge.vault import SecretVault, UnsupportedPlatform, VaultError, require_windows

EXIT_ERROR, EXIT_CONFIG, EXIT_REVOKED = 1, 2, 3


def _stdin_is_console() -> bool:
    """True only for an interactive console (on Windows the NUL device also claims to be a TTY)."""
    try:
        if sys.stdin is None or not sys.stdin.isatty():
            return False
        if sys.platform == "win32":
            import ctypes
            import msvcrt
            mode = ctypes.c_uint32()
            return bool(ctypes.windll.kernel32.GetConsoleMode(msvcrt.get_osfhandle(sys.stdin.fileno()), ctypes.byref(mode)))
        return True
    except (OSError, ValueError, AttributeError):
        return False


def _read_password_stdin() -> str:
    data = sys.stdin.buffer.readline() if hasattr(sys.stdin, "buffer") else sys.stdin.readline().encode("utf-8")
    pw = data.decode("utf-8-sig", errors="strict").rstrip("\r\n")
    return pw


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="python -m aivision_edge", description="Technobren AI Vision Edge Connector",
                                 epilog="Exit codes:" + __doc__.split("Exit codes:", 1)[1],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version=f"aivision-edge {__version__}")
    ap.add_argument("--instance", help="install name; data in .local\\edge-<instance> (default 'default' or AIV_EDGE_INSTANCE)")
    ap.add_argument("--data-dir", help="data directory (overrides --instance and AIV_EDGE_DATA_DIR)")
    ap.add_argument("-v", "--verbose", action="store_true", help="debug output on the console")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("pair", help="pair this install with a site")
    p.add_argument("--api", required=True, help="cloud API base URL, e.g. https://api.example or http://127.0.0.1:8200")
    p.add_argument("--code", required=True, help="pairing code from the dashboard (XXXX-XXXX)")
    p.add_argument("--name", required=True, help="device name shown in the dashboard")
    p.add_argument("--timeout", type=float, default=15 * 60, help="give up after this many seconds (default 900)")

    r = sub.add_parser("recorder", help="manage recorders")
    rsub = r.add_subparsers(dest="rcmd", required=True)
    ra = rsub.add_parser("add", help="add a recorder (one credentialed attempt)")
    ra.add_argument("--host", required=True, help="recorder IP address (private or loopback IP literal)")
    ra.add_argument("--port", type=int, default=554)
    ra.add_argument("--user", required=True)
    ra.add_argument("--password-stdin", action="store_true", help="read the password from the first line of stdin")
    ra.add_argument("--adapter", required=True, choices=["generic_rtsp", "mock"],
                    help="generic_rtsp for a real recorder or camera (with --paths); mock only for the aivision_sim simulator")
    ra.add_argument("--paths", nargs="+", help="stream paths for generic_rtsp ('path' or 'key=path'; a query string such as "
                    "'cam/realmonitor?channel=1&subtype=0' is allowed)")
    ra.add_argument("--name", help="recorder display name")
    ra.add_argument("--allow-basic", action="store_true", help="allow HTTP Basic (password sent unencrypted) if Digest is not offered")
    rsub.add_parser("list", help="list recorders")

    rr = sub.add_parser("run", help="run the agent loop")
    rr.add_argument("--pump", choices=["ffmpeg", "logging"], default="ffmpeg",
                    help="media pump for forwarding cameras: ffmpeg (default) or logging (decisions only, no video)")
    s = sub.add_parser("status", help="show pairing and agent status")
    s.add_argument("--json", action="store_true")
    u = sub.add_parser("unpair", help="erase the device secret locally")
    u.add_argument("--wipe-recorders", action="store_true", help="also erase recorder credentials and inventory")
    return ap


def cmd_status(dd: DataDir, as_json: bool) -> int:
    st = dd.load_state()
    snap = read_json(dd.status_file, None)
    running = AgentLock(dd.lock_file).held_by_other()
    doc = {"data_dir": str(dd.path), "paired": st.paired, "api": st.api_base, "device_id": st.device_id, "site_id": st.site_id,
           "device_name": st.device_name, "paired_at": st.paired_at, "revoked_at": st.revoked_at, "agent_running": running,
           "recorders": [{"local_id": r.local_id, "name": r.name, "adapter": r.adapter, "host": r.host, "port": r.port,
                          "cloud_id": r.cloud_id, "channels": [c.channel_key for c in r.channels],
                          "last_status": ((snap or {}).get("recorders") or {}).get(r.local_id, {}).get("status"),
                          "last_error": ((snap or {}).get("recorders") or {}).get(r.local_id, {}).get("error")}
                         for r in st.recorders],
           "agent_snapshot": {k: (snap or {}).get(k) for k in ("pid", "updated_at", "cloud", "forwarding")} if snap else None,
           "log_file": str(dd.log_file)}
    if as_json:
        print(json.dumps(doc, indent=2, default=str))
        return 0
    print(f"Data directory : {doc['data_dir']}")
    if st.revoked_at:
        print(f"Pairing        : REVOKED at {st.revoked_at} (device {st.device_id}); pair again with a new code")
    elif st.paired:
        print(f"Pairing        : paired as '{st.device_name}' device {st.device_id}, site {st.site_id}, API {st.api_base}")
    else:
        print("Pairing        : not paired")
    print(f"Agent          : {'running' if running else 'not running'}")
    if snap:
        c = snap.get("cloud") or {}
        print(f"Last snapshot  : {snap.get('updated_at')} (cloud ok at {c.get('last_ok_at')}, heartbeats {c.get('heartbeats')})")
        if c.get("last_error"):
            print(f"Last error     : {c['last_error']}")
    print(f"Recorders      : {len(st.recorders)}")
    for r in doc["recorders"]:
        print(f"  - {r['name']} [{r['adapter']}] {r['host']}:{r['port']} cloud={r['cloud_id']} channels={','.join(r['channels'])} "
              f"status={r['last_status'] or 'unknown'}")
        if r["last_error"]:
            print(f"      {r['last_error']}")
    print(f"Log            : {doc['log_file']}")
    return 0


def cmd_unpair(dd: DataDir, wipe_recorders: bool, log: logging.Logger) -> int:
    if AgentLock(dd.lock_file).held_by_other():
        print("The agent is running for this data directory; stop it first.")
        return EXIT_CONFIG
    st = dd.load_state()
    vault = SecretVault(dd.vault_file, dd.entropy_file)
    removed = vault.delete("device_secret")
    device = st.device_id
    st.api_base = st.device_id = st.site_id = st.paired_at = st.revoked_at = st.pending_pairing_id = None
    for r in st.recorders:
        r.cloud_id = None
        for c in r.channels:
            c.cloud_id = None
    if wipe_recorders:
        for r in st.recorders:
            vault.delete(r.secret_name)
        st.recorders = []
        if not vault.names():
            vault.wipe()
    dd.save_state(st)
    logs.log_event(log, "edge.unpaired", "device secret erased locally", device_id=device, wiped_recorders=wipe_recorders)
    print(f"Unpaired locally{' (device ' + device + ')' if device else ''}: device secret "
          f"{'erased' if removed else 'was not present'}{'; recorder credentials erased' if wipe_recorders else ''}. "
          "Revoke the device in the dashboard as well if it is still listed.")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        require_windows()
        dd = DataDir(Path(args.data_dir) if args.data_dir else resolve_data_dir(args.instance)).ensure()
    except (UnsupportedPlatform, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return EXIT_CONFIG
    console = logging.DEBUG if args.verbose else (logging.INFO if args.cmd == "run" else logging.WARNING)
    log = logs.setup(dd.path, console_level=console)
    try:
        if args.cmd == "pair":
            from aivision_edge.pairing import pair
            return pair(dd, log, api=args.api, code=args.code, name=args.name, timeout_s=args.timeout)
        if args.cmd == "recorder" and args.rcmd == "add":
            if args.password_stdin:
                password = _read_password_stdin()
            elif _stdin_is_console():
                password = getpass.getpass(f"Password for {args.user}@{args.host}: ")
            else:
                print("error: give the password with --password-stdin (never on the command line)", file=sys.stderr)
                return EXIT_CONFIG
            from aivision_edge.recorders import add_recorder
            return add_recorder(dd, log, host=args.host, port=args.port, user=args.user, password=password,
                                adapter_key=args.adapter, paths=args.paths, name=args.name, allow_basic=args.allow_basic)
        if args.cmd == "recorder" and args.rcmd == "list":
            st = dd.load_state()
            for r in st.recorders:
                print(f"{r.local_id}  {r.name}  [{r.adapter}] {r.host}:{r.port}  cloud={r.cloud_id}  "
                      f"channels={','.join(c.channel_key for c in r.channels)}")
            return 0
        if args.cmd == "run":
            from aivision_edge.agent import Agent
            forwarder = None
            if args.pump == "ffmpeg":
                from aivision_edge.pump import FfmpegForwarder
                forwarder = FfmpegForwarder(log, dd.path / "pump")
            rc = Agent(dd, log, forwarder=forwarder).run()
            if rc == EXIT_REVOKED:
                print("This edge device has been revoked in the dashboard. The agent stopped and erased its device secret. "
                      "Pair again with a new code to reconnect.", file=sys.stderr, flush=True)
            return rc
        if args.cmd == "status":
            return cmd_status(dd, args.json)
        if args.cmd == "unpair":
            return cmd_unpair(dd, args.wipe_recorders, log)
    except KeyboardInterrupt:
        print("interrupted", file=sys.stderr)
        return EXIT_ERROR
    except (ConfigError, VaultError) as e:
        log.error(str(e))
        return EXIT_CONFIG
    except Exception as e:  # noqa: BLE001 - last-resort: logged (redacted) with traceback
        log.exception(f"unexpected error: {type(e).__name__}: {e}")
        return EXIT_ERROR
    finally:
        logs.flush()
    return EXIT_CONFIG
