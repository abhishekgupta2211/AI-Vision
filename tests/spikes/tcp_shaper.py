"""Asyncio TCP shaper and fault proxy for spike P0-6 (docs/phases/PHASE0_SPIKES.md section 3).

Listens on 127.0.0.1:18322 (media) and relays every accepted TCP connection byte for byte to 127.0.0.1:8322 (the cloud
RTSPS listener). TLS passes through untouched (the shaper never decrypts), so certificate pinning still works end to end.

Per direction ("up" = client -> server, i.e. edge -> cloud; "down" = server -> client):
- rate limit: one token bucket per direction shared by all connections (one uplink), in bytes/s, with a burst of
  16 KiB by default, paid in 1460-byte pieces. The shaper reads from a socket only as fast as the bucket allows, so the
  sender is throttled by TCP flow control (no packet loss; queueing happens in socket buffers, as on a bloated uplink);
- one-way delay plus jitter: each piece is released at max(departure + delay + U(-jitter, +jitter), previous release)
  so byte order is preserved;
- blackhole (link cut): no byte moves in either direction and nothing is closed. New connections are accepted (the
  kernel completes the TCP handshake) but held with no upstream connection until the link is restored. On restore every
  held or open connection resumes; a side that closed meanwhile is closed on the other side as soon as it is read, as a
  TCP reset would do after the restore.

Each accepted connection is attributed to the local process that owns the client socket (psutil), so per-pump bytes and
reconnects can be separated while several pumps share the link. The process asks Windows for a 1 ms timer resolution
(timeBeginPeriod, per process, released on exit) so that delays are not quantised to 15.6 ms.

Control: newline-delimited JSON on 127.0.0.1:18900, one request per line, one JSON answer per line:
  {"cmd": "ping"} | {"cmd": "stats"} | {"cmd": "conns"} | {"cmd": "hist", "reset": true} | {"cmd": "quit"}
  {"cmd": "set", "rate_up": <bytes/s or null>, "rate_down": ..., "burst": <bytes>, "delay_up": <s>, "delay_down": <s>,
   "jitter_up": <s>, "jitter_down": <s>, "blackhole": <bool>}  (only the keys given are changed)

Run: python tcp_shaper.py --listen 127.0.0.1:18322 --target 127.0.0.1:8322 --control 127.0.0.1:18900
"""
from __future__ import annotations

import argparse
import asyncio
import json
import random
import socket
import sys
import time
from collections import deque

PIECE = 1460
READ_SIZE = 16384
DIRS = ("up", "down")


class Hist:
    """Millisecond histogram (0..20 s) of delays."""

    def __init__(self) -> None:
        self.bins: dict[int, int] = {}
        self.n = 0
        self.total = 0.0
        self.min = None
        self.max = None

    def add(self, s: float) -> None:
        ms = max(0, min(20000, int(round(s * 1000))))
        self.bins[ms] = self.bins.get(ms, 0) + 1
        self.n += 1
        self.total += s
        self.min = s if self.min is None else min(self.min, s)
        self.max = s if self.max is None else max(self.max, s)

    def pct(self, q: float) -> float | None:
        if not self.n:
            return None
        want, acc = q * self.n, 0
        for ms in sorted(self.bins):
            acc += self.bins[ms]
            if acc >= want:
                return ms / 1000
        return max(self.bins) / 1000

    def summary(self) -> dict:
        if not self.n:
            return {"n": 0}
        return {"n": self.n, "mean_ms": round(self.total / self.n * 1000, 2), "min_ms": round(self.min * 1000, 2),
                "p05_ms": round(self.pct(0.05) * 1000, 1), "p50_ms": round(self.pct(0.50) * 1000, 1),
                "p95_ms": round(self.pct(0.95) * 1000, 1), "p99_ms": round(self.pct(0.99) * 1000, 1),
                "max_ms": round(self.max * 1000, 2)}


class Bucket:
    """Token bucket shared by every connection in one direction; FIFO through a lock."""

    def __init__(self, shaper: "Shaper", d: str) -> None:
        self.s, self.d = shaper, d
        self.tokens = float(shaper.burst)
        self.t = time.monotonic()
        self.lock = asyncio.Lock()
        self.waits = 0

    async def take(self, n: int) -> None:
        async with self.lock:
            while True:
                rate = self.s.rate[self.d]
                now = time.monotonic()
                if rate is None:
                    self.tokens, self.t = float(self.s.burst), now
                    return
                self.tokens = min(float(self.s.burst), self.tokens + (now - self.t) * rate)
                self.t = now
                if self.tokens >= n:
                    self.tokens -= n
                    return
                self.waits += 1
                await asyncio.sleep(min(0.05, (n - self.tokens) / rate))


class Conn:
    def __init__(self, cid: int, peer: tuple) -> None:
        self.id = cid
        self.peer = f"{peer[0]}:{peer[1]}"
        self.peer_port = peer[1]
        self.opened = time.monotonic()
        self.upstream_at = None
        self.upstream_local = None
        self.closed = None
        self.reason = None
        self.owner_pid = None
        self.owner = None
        self.held_s = 0.0
        self.b = {"up_in": 0, "up_out": 0, "down_in": 0, "down_out": 0}

    def row(self) -> dict:
        return {"id": self.id, "peer": self.peer, "owner": self.owner, "owner_pid": self.owner_pid,
                "opened": round(self.opened, 4), "upstream_at": round(self.upstream_at, 4) if self.upstream_at else None,
                "upstream_local": self.upstream_local, "held_s": round(self.held_s, 3),
                "closed": round(self.closed, 4) if self.closed else None, "reason": self.reason, **self.b}


class Shaper:
    def __init__(self, listen: tuple, target: tuple, control: tuple, seed: int) -> None:
        self.listen, self.target, self.control = listen, target, control
        self.rng = random.Random(seed)
        self.burst = 16384
        self.rate = {"up": None, "down": None}
        self.delay = {"up": 0.0, "down": 0.0}
        self.jitter = {"up": 0.0, "down": 0.0}
        self.link_open: asyncio.Event | None = None
        self.buckets: dict[str, Bucket] = {}
        self.conns: list[Conn] = []
        self.totals = {"up_in": 0, "up_out": 0, "down_in": 0, "down_out": 0, "accepted": 0, "upstream_connects": 0,
                       "upstream_connect_failures": 0}
        self.applied = {d: Hist() for d in DIRS}     # release time - departure from the bucket (delay + jitter + timer)
        self.residence = {d: Hist() for d in DIRS}   # release time - read from the socket (adds bucket queueing)
        self.events: list[dict] = []
        self.started = time.monotonic()
        self.stop_ev: asyncio.Event | None = None

    # ---- configuration
    def config(self) -> dict:
        return {"rate_up": self.rate["up"], "rate_down": self.rate["down"], "burst": self.burst,
                "delay_up": self.delay["up"], "delay_down": self.delay["down"], "jitter_up": self.jitter["up"],
                "jitter_down": self.jitter["down"], "blackhole": not self.link_open.is_set()}

    def apply(self, req: dict) -> dict:
        for d in DIRS:
            if f"rate_{d}" in req:
                v = req[f"rate_{d}"]
                self.rate[d] = float(v) if v else None
            if f"delay_{d}" in req:
                self.delay[d] = max(0.0, float(req[f"delay_{d}"]))
            if f"jitter_{d}" in req:
                self.jitter[d] = max(0.0, float(req[f"jitter_{d}"]))
        if "burst" in req:
            self.burst = max(PIECE, int(req["burst"]))
        if "blackhole" in req:
            if req["blackhole"]:
                self.link_open.clear()
            else:
                self.link_open.set()
        cfg = self.config()
        self.events.append({"t": round(time.monotonic(), 4), "set": {k: v for k, v in req.items() if k != "cmd"}, "config": cfg})
        return cfg

    # ---- attribution
    def _owner(self, peer_port: int) -> tuple:
        try:
            import psutil
            for k in psutil.net_connections(kind="tcp4"):
                if k.laddr and k.laddr.port == peer_port and k.raddr and k.raddr.port == self.listen[1] and k.pid:
                    try:
                        return k.pid, psutil.Process(k.pid).name()
                    except psutil.Error:
                        return k.pid, None
        except Exception as e:  # attribution is best effort
            return None, f"error: {type(e).__name__}"
        return None, None

    async def attribute(self, c: Conn) -> None:
        loop = asyncio.get_running_loop()
        c.owner_pid, c.owner = await loop.run_in_executor(None, self._owner, c.peer_port)

    # ---- data path
    async def _rx(self, c: Conn, d: str, reader: asyncio.StreamReader, st: dict) -> None:
        q, ev = st["q"], st["ev"]
        try:
            while True:
                await self.link_open.wait()
                data = await reader.read(READ_SIZE)
                t_in = time.monotonic()
                if not data:
                    st["reason"] = "eof"
                    break
                c.b[f"{d}_in"] += len(data)
                self.totals[f"{d}_in"] += len(data)
                for i in range(0, len(data), PIECE):
                    piece = data[i:i + PIECE]
                    await self.buckets[d].take(len(piece))
                    await self.link_open.wait()
                    t_dep = time.monotonic()
                    j = self.jitter[d]
                    dl = self.delay[d] + (self.rng.uniform(-j, j) if j else 0.0)
                    due = max(t_dep + max(0.0, dl), st["last"])
                    st["last"] = due
                    q.append((due, piece, t_in, t_dep))
                    ev.set()
        except (ConnectionError, OSError) as e:
            st["reason"] = type(e).__name__
        q.append((max(time.monotonic() + self.delay[d], st["last"]), None, None, None))
        ev.set()

    async def _tx(self, c: Conn, d: str, writer: asyncio.StreamWriter, st: dict) -> str:
        q, ev = st["q"], st["ev"]
        while True:
            while not q:
                ev.clear()
                await ev.wait()
            due, piece, t_in, t_dep = q.popleft()
            while True:
                dt = due - time.monotonic()
                if dt > 0:
                    await asyncio.sleep(dt)
                if self.link_open.is_set():
                    break
                await self.link_open.wait()
            if piece is None:
                return "eof"
            writer.write(piece)
            await writer.drain()
            now = time.monotonic()
            c.b[f"{d}_out"] += len(piece)
            self.totals[f"{d}_out"] += len(piece)
            self.applied[d].add(now - t_dep)
            self.residence[d].add(now - t_in)

    async def pipe(self, c: Conn, d: str, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> str:
        st = {"q": deque(), "ev": asyncio.Event(), "last": 0.0, "reason": None}
        rx = asyncio.create_task(self._rx(c, d, reader, st))
        tx = asyncio.create_task(self._tx(c, d, writer, st))
        done, _ = await asyncio.wait({rx, tx}, return_when=asyncio.FIRST_COMPLETED)
        if tx in done:
            rx.cancel()
            exc = tx.exception() if not tx.cancelled() else None
            return f"{d} write {type(exc).__name__}" if exc else f"{d} {st['reason'] or 'eof'}"
        try:
            await asyncio.wait_for(tx, timeout=30)
        except (asyncio.TimeoutError, ConnectionError, OSError) as e:
            tx.cancel()
            return f"{d} {st['reason'] or 'eof'} (flush {type(e).__name__})"
        return f"{d} {st['reason'] or 'eof'}"

    async def handle(self, r_cli: asyncio.StreamReader, w_cli: asyncio.StreamWriter) -> None:
        self.totals["accepted"] += 1
        c = Conn(self.totals["accepted"], w_cli.get_extra_info("peername") or ("?", 0))
        self.conns.append(c)
        asyncio.create_task(self.attribute(c))
        w_up = None
        try:
            if not self.link_open.is_set():
                t = time.monotonic()
                await self.link_open.wait()
                c.held_s = time.monotonic() - t
            try:
                r_up, w_up = await asyncio.open_connection(*self.target)
            except OSError as e:
                self.totals["upstream_connect_failures"] += 1
                c.reason = f"upstream connect {type(e).__name__}"
                return
            self.totals["upstream_connects"] += 1
            c.upstream_at = time.monotonic()
            sn = w_up.get_extra_info("sockname")
            c.upstream_local = f"{sn[0]}:{sn[1]}" if sn else None
            for w in (w_cli, w_up):
                s = w.get_extra_info("socket")
                if s is not None:
                    try:
                        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                    except OSError:
                        pass
            up = asyncio.create_task(self.pipe(c, "up", r_cli, w_up))
            down = asyncio.create_task(self.pipe(c, "down", r_up, w_cli))
            done, pending = await asyncio.wait({up, down}, return_when=asyncio.FIRST_COMPLETED)
            first = next(iter(done))
            c.reason = first.result() if not first.cancelled() and first.exception() is None else f"error {first.exception()!r}"
            for w in (w_cli, w_up):
                w.close()
            for p in pending:
                try:
                    await asyncio.wait_for(p, timeout=5)
                except (asyncio.TimeoutError, Exception):
                    p.cancel()
        finally:
            c.closed = time.monotonic()
            for w in (w_cli, w_up):
                if w is not None:
                    try:
                        w.close()
                    except Exception:
                        pass

    # ---- control
    def by_owner(self) -> dict:
        out: dict = {}
        for c in self.conns:
            o = out.setdefault(c.owner or "unknown", {"accepted": 0, "open": 0, "up_in": 0, "up_out": 0, "down_in": 0, "down_out": 0})
            o["accepted"] += 1
            o["open"] += c.closed is None
            for k, v in c.b.items():
                o[k] += v
        return out

    def stats(self) -> dict:
        return {"t": round(time.monotonic(), 4), "config": self.config(), "totals": dict(self.totals),
                "open_conns": sum(c.closed is None for c in self.conns), "by_owner": self.by_owner(),
                "bucket_waits": {d: self.buckets[d].waits for d in DIRS}}

    async def control_client(self, r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
        try:
            while True:
                line = await r.readline()
                if not line:
                    break
                try:
                    req = json.loads(line.decode("utf-8"))
                    cmd = req.get("cmd")
                    if cmd == "ping":
                        ans = {"ok": True, "t": round(time.monotonic(), 4), "config": self.config()}
                    elif cmd == "set":
                        ans = {"ok": True, "t": round(time.monotonic(), 4), "config": self.apply(req)}
                    elif cmd == "stats":
                        ans = {"ok": True, **self.stats()}
                    elif cmd == "conns":
                        ans = {"ok": True, "t": round(time.monotonic(), 4), "conns": [c.row() for c in self.conns], "events": self.events}
                    elif cmd == "hist":
                        ans = {"ok": True, "t": round(time.monotonic(), 4),
                               "applied": {d: self.applied[d].summary() for d in DIRS},
                               "residence": {d: self.residence[d].summary() for d in DIRS}}
                        if req.get("reset"):
                            self.applied = {d: Hist() for d in DIRS}
                            self.residence = {d: Hist() for d in DIRS}
                    elif cmd == "quit":
                        ans = {"ok": True}
                        self.stop_ev.set()
                    else:
                        ans = {"ok": False, "error": f"unknown cmd {cmd!r}"}
                except (ValueError, TypeError, KeyError) as e:
                    ans = {"ok": False, "error": f"{type(e).__name__}: {e}"}
                w.write((json.dumps(ans) + "\n").encode("utf-8"))
                await w.drain()
        except (ConnectionError, OSError):
            pass
        finally:
            w.close()

    async def run(self) -> None:
        self.link_open = asyncio.Event()
        self.link_open.set()
        self.stop_ev = asyncio.Event()
        self.buckets = {d: Bucket(self, d) for d in DIRS}
        media = await asyncio.start_server(self.handle, self.listen[0], self.listen[1])
        ctl = await asyncio.start_server(self.control_client, self.control[0], self.control[1])
        print(f"listening media={self.listen[0]}:{self.listen[1]} control={self.control[0]}:{self.control[1]} "
              f"target={self.target[0]}:{self.target[1]}", flush=True)
        await self.stop_ev.wait()
        media.close()
        ctl.close()
        print("stopped", flush=True)


def _addr(s: str) -> tuple[str, int]:
    h, _, p = s.rpartition(":")
    return h, int(p)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--listen", default="127.0.0.1:18322")
    ap.add_argument("--target", default="127.0.0.1:8322")
    ap.add_argument("--control", default="127.0.0.1:18900")
    ap.add_argument("--seed", type=int, default=6)
    a = ap.parse_args()
    listen, target, control = _addr(a.listen), _addr(a.target), _addr(a.control)
    for h, _ in (listen, control):
        if not h.startswith("127."):
            print(f"refusing non-loopback address {h}", file=sys.stderr)
            return 2
    winmm = None
    if sys.platform == "win32":
        try:
            import ctypes
            winmm = ctypes.WinDLL("winmm")
            winmm.timeBeginPeriod(1)
        except OSError:
            winmm = None
    try:
        asyncio.run(Shaper(listen, target, control, a.seed).run())
    finally:
        if winmm is not None:
            winmm.timeEndPeriod(1)
    return 0


# ---------------------------------------------------------------------------------------------------------------
# client side (used by the spike test)


class ShaperClient:
    """One control request per TCP connection to the shaper's control port."""

    def __init__(self, host: str = "127.0.0.1", port: int = 18900, timeout: float = 5.0) -> None:
        self.host, self.port, self.timeout = host, port, timeout

    def cmd(self, cmd: str, **kw) -> dict:
        with socket.create_connection((self.host, self.port), timeout=self.timeout) as s:
            s.sendall((json.dumps({"cmd": cmd, **kw}) + "\n").encode("utf-8"))
            buf = b""
            while not buf.endswith(b"\n"):
                chunk = s.recv(1 << 20)
                if not chunk:
                    break
                buf += chunk
        return json.loads(buf.decode("utf-8"))


if __name__ == "__main__":
    sys.exit(main())
