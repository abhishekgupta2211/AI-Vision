"""WHEP playback in the installed Microsoft Edge, driven by Playwright (spike P0-3b; reused by P0-8).

Phase 0 rules (docs/phases/PHASE0_SPIKES.md section 1) that this module encodes:
- Playwright drives only the installed Edge: channel="msedge", headless, Playwright's throwaway profile in TEMP (aiv.ps1
  points TEMP at .local\\tmp). Never 'playwright install', never a browser download. Edge keeps its sandbox
  (chromium_sandbox=True, so Playwright does not add --no-sandbox); any extra switch is passed explicitly and recorded.
- The page is our own minimal WHEP reader (WHEP_PAGE). open_client_page() first navigates to a URL on the MediaMTX WebRTC
  origin (a real loopback response) and then replaces the document with WHEP_PAGE (Playwright set_content keeps the URL),
  so WHEP requests are same-origin loopback requests: no CORS preflight and no Private/Local Network Access permission.
- Clean-up is checked: EdgeSession.close() closes the browser and the driver, then reports (and kills) any process of
  the session's tree (driver node.exe, msedge.exe, identity_helper.exe) that survived, and whether Playwright's temporary
  profile folder was removed.

Contents:
- WHEP_PAGE: window.aivWhep.start(cfg) -> tile index. RTCPeerConnection({iceServers: []}), one recvonly video transceiver,
  non-trickle offer (waits for ICE gathering, at most cfg.gatherTimeoutMs), POST application/sdp to cfg.url (optional
  Basic auth), applies the answer and plays the track in a muted <video>. It records an event timeline (ICE and
  connection states, WHEP status, video events), the first presented frame (requestVideoFrameCallback; a currentTime > 0
  poll as a fallback) and counts presented frames. aivWhep.state(i), aivWhep.snapshot(i) (video state, inbound-rtp,
  codec and the selected ICE candidate pair from getStats), aivWhep.allCandidates(i) and aivWhep.stop(i) (WHEP DELETE,
  then close).
- WEBRTC_LOOPBACK / cloud_whep_config: the MediaMTX WebRTC settings that keep WHEP and ICE on loopback (HTTP
  127.0.0.1:8889, ICE UDP 127.0.0.1:8189 only, no interface IPs, no ICE servers, no TCP ICE) and a cloud config whose
  paths pull RTSP sources over TCP.
- EdgeSession: Playwright driver + Edge + one page; merges extra --disable-features into Playwright's list; tracks the
  browser's process tree, versions and real command line; close() reports leftovers and the temporary profile.
- open_client_page / start_tile / tile_state / snapshot / all_candidates / wait_first_frame / milestones / watch /
  stop_tile: drive and sample a tile. summarise_watch: frames decoded over the window, currentTime advance, longest
  stall, sizes seen, ICE pair.
- whep_post_status: a WHEP POST from Python (e.g. to show that a missing or wrong password gets 401).
- browser_tree / tree_resources / NetSampler / is_loopback / is_edge_label: process and socket checks.
- firewall_rule_counts: read-only Windows Firewall query (rules for D:\\AI Vision programs and msedge.exe, total).
- host_addresses / redact_host_addresses / redact_candidate: keep the PC's own LAN/IPv6 addresses out of evidence.

Edge facts found by spike P0-3b (Edge 158, Playwright 1.65.2; docs/adr/0004-media-server.md):
- no extra switch is needed for WHEP over loopback: Chromium's ICE sockets (bound to 0.0.0.0 and :: in its default
  no-camera-permission mode) reach MediaMTX's 127.0.0.1:8189 host candidate and the pair is local prflx 127.0.0.1 <->
  remote host 127.0.0.1:8189; --allow-loopback-in-peer-connection is not needed;
- Edge's own sockets are not loopback-only: ICE UDP on 0.0.0.0/:: (ephemeral), the mDNS responder on 0.0.0.0:5353 and
  :::5353 (host-candidate obfuscation), QUIC sockets, and outbound HTTPS to Microsoft services despite Playwright's
  --disable-background-networking. HARDENED_SWITCHES / HARDENED_FEATURES remove the mDNS responder (then the offer
  carries the PC's real addresses instead of .local names), QUIC and the network service's internet traffic; the ICE
  sockets stay, and so does a connection made by the browser process itself.
"""
from __future__ import annotations

import base64
import os
import re
import socket
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import psutil

import media_helpers as mh

EDGE_EXE_CANDIDATES = (Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
                       Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"))
PROFILE_PREFIX = "playwright_chromiumdev_profile-"  # Playwright's throwaway --user-data-dir name (created in TEMP)

WHEP_PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>aiv WHEP client</title>
<style>body{margin:0;background:#111}video{display:block;width:640px;height:360px;background:#000;margin:0 0 4px 0}</style>
</head><body>
<script>
(() => {
  'use strict';
  const r1 = (x) => Math.round(x * 10) / 10;
  const pick = (o, keys) => { if (!o) return null; const out = {}; for (const k of keys) if (o[k] !== undefined) out[k] = o[k]; return out; };
  const INBOUND = ['framesDecoded', 'framesReceived', 'framesDropped', 'keyFramesDecoded', 'framesRendered', 'frameWidth', 'frameHeight',
    'framesPerSecond', 'packetsReceived', 'packetsLost', 'bytesReceived', 'jitter', 'jitterBufferDelay', 'jitterBufferEmittedCount',
    'totalDecodeTime', 'totalProcessingDelay', 'totalInterFrameDelay', 'freezeCount', 'totalFreezesDuration', 'pauseCount',
    'totalPausesDuration', 'nackCount', 'pliCount', 'firCount', 'decoderImplementation', 'powerEfficientDecoder', 'codecId'];
  const CAND = ['address', 'port', 'protocol', 'candidateType', 'networkType', 'relayProtocol', 'tcpType', 'url', 'priority'];
  const PAIR = ['state', 'nominated', 'bytesReceived', 'bytesSent', 'packetsReceived', 'currentRoundTripTime', 'totalRoundTripTime',
    'requestsSent', 'requestsReceived', 'responsesReceived', 'responsesSent', 'consentRequestsSent'];
  const aiv = window.aivWhep = { tiles: [], rvfcSupported: 'requestVideoFrameCallback' in HTMLVideoElement.prototype };

  function waitGathering(pc, ms) {
    if (pc.iceGatheringState === 'complete') return Promise.resolve('complete');
    return new Promise((resolve) => {
      let t = null;
      const onch = () => { if (pc.iceGatheringState === 'complete') done('complete'); };
      const done = (why) => { pc.removeEventListener('icegatheringstatechange', onch); clearTimeout(t); resolve(why); };
      t = setTimeout(() => done('timeout'), ms);
      pc.addEventListener('icegatheringstatechange', onch);
    });
  }

  aiv.start = function (cfg) {
    const tile = { id: aiv.tiles.length, url: cfg.url, t0: performance.now(), events: [], frames: 0, firstFrame: null,
      firstCurrentTime: null, lastMeta: null, sessionUrl: null, whepStatus: null, whepHeaders: null, error: null, done: false,
      localCandidates: [], offerCandidates: [], answerCandidates: [], answerVideo: null, offerCodecs: [] };
    aiv.tiles.push(tile);
    const since = () => r1(performance.now() - tile.t0);
    const ev = (name, detail) => tile.events.push({ t_ms: since(), ev: name, detail: detail === undefined ? null : detail });
    const headers = { 'Content-Type': 'application/sdp' };
    if (cfg.user) headers.Authorization = 'Basic ' + btoa(cfg.user + ':' + (cfg.pass || ''));
    tile.authHeaders = cfg.user ? { Authorization: headers.Authorization } : {};
    const video = document.createElement('video');
    video.id = 'tile' + tile.id; video.muted = true; video.autoplay = true; video.playsInline = true;
    document.body.appendChild(video);
    tile.video = video;
    ['loadedmetadata', 'loadeddata', 'canplay', 'playing', 'waiting', 'stalled', 'resize', 'error', 'emptied', 'ended', 'pause'].forEach((n) =>
      video.addEventListener(n, () => ev('video:' + n, (n === 'resize' || n === 'loadedmetadata') ? video.videoWidth + 'x' + video.videoHeight : null)));
    if (aiv.rvfcSupported) {
      const onFrame = (now, m) => {
        tile.frames += 1;
        tile.lastMeta = { presentedFrames: m.presentedFrames, width: m.width, height: m.height, mediaTime: m.mediaTime,
          rtpTimestamp: m.rtpTimestamp === undefined ? null : m.rtpTimestamp,
          receiveTime_ms: m.receiveTime === undefined ? null : r1(m.receiveTime - tile.t0),
          processingDuration: m.processingDuration === undefined ? null : m.processingDuration };
        if (tile.firstFrame === null) {
          tile.firstFrame = { t_ms: r1(now - tile.t0), width: m.width, height: m.height, presentedFrames: m.presentedFrames,
            receiveTime_ms: tile.lastMeta.receiveTime_ms };
          ev('first-frame', m.width + 'x' + m.height);
        }
        video.requestVideoFrameCallback(onFrame);
      };
      video.requestVideoFrameCallback(onFrame);
    }
    const poll = setInterval(() => {
      if (tile.firstCurrentTime === null && video.currentTime > 0) {
        tile.firstCurrentTime = { t_ms: since(), currentTime: video.currentTime, size: video.videoWidth + 'x' + video.videoHeight };
        ev('currentTime>0');
      }
      if (tile.firstCurrentTime !== null || tile.error) clearInterval(poll);
    }, 10);
    const pc = new RTCPeerConnection({ iceServers: [] });
    tile.pc = pc;
    pc.addEventListener('iceconnectionstatechange', () => ev('ice:' + pc.iceConnectionState));
    pc.addEventListener('connectionstatechange', () => ev('pc:' + pc.connectionState));
    pc.addEventListener('icegatheringstatechange', () => ev('gathering:' + pc.iceGatheringState));
    pc.addEventListener('icecandidate', (e) => { if (e.candidate && e.candidate.candidate) tile.localCandidates.push(e.candidate.candidate); });
    pc.addEventListener('icecandidateerror', (e) => ev('icecandidateerror', e.errorCode + ' ' + e.errorText));
    pc.addEventListener('track', (e) => {
      ev('track', e.track.kind);
      video.srcObject = (e.streams && e.streams[0]) ? e.streams[0] : new MediaStream([e.track]);
      video.play().catch((err) => ev('play-rejected', String(err)));
    });
    pc.addTransceiver('video', { direction: 'recvonly' });
    tile.promise = (async () => {
      try {
        const offer = await pc.createOffer();
        await pc.setLocalDescription(offer);
        ev('offer-set');
        ev('gathered', await waitGathering(pc, cfg.gatherTimeoutMs || 3000));
        const sdp = pc.localDescription.sdp;
        const ol = sdp.split(/\r?\n/);
        tile.offerCandidates = ol.filter((l) => l.startsWith('a=candidate:'));
        tile.offerCodecs = [...new Set(ol.filter((l) => l.startsWith('a=rtpmap:')).map((l) => l.split(' ')[1].split('/')[0]))];
        const res = await fetch(cfg.url, { method: 'POST', headers, body: sdp, cache: 'no-store' });
        tile.whepStatus = res.status;
        ev('whep-post', res.status);
        if (res.status !== 201) { tile.error = 'WHEP POST ' + res.status + ': ' + (await res.text()).slice(0, 300); ev('error', tile.error); return; }
        const loc = res.headers.get('Location');
        tile.sessionUrl = loc ? new URL(loc, cfg.url).href : null;
        tile.whepHeaders = { location: loc ? loc.replace(/[0-9a-f-]{36}/, '<session-uuid>') : null, contentType: res.headers.get('Content-Type'),
          etag: res.headers.get('ETag') !== null, acceptPatch: res.headers.get('Accept-Patch'), link: res.headers.get('Link') };
        const answer = await res.text();
        const al = answer.split(/\r?\n/);
        tile.answerCandidates = al.filter((l) => l.startsWith('a=candidate:'));
        tile.answerVideo = { rtpmap: al.filter((l) => l.startsWith('a=rtpmap:')), fmtp: al.filter((l) => l.startsWith('a=fmtp:')),
          direction: al.filter((l) => /^a=(sendonly|recvonly|sendrecv|inactive)$/.test(l)), iceLite: al.includes('a=ice-lite'),
          setup: al.filter((l) => l.startsWith('a=setup:')), endOfCandidates: al.includes('a=end-of-candidates') };
        await pc.setRemoteDescription({ type: 'answer', sdp: answer });
        ev('answer-set');
      } catch (err) {
        tile.error = String((err && err.stack) || err);
        ev('error', String(err));
      } finally {
        tile.done = true;
      }
    })();
    return tile.id;
  };

  aiv.state = function (i) {
    const t = aiv.tiles[i];
    return { id: t.id, done: t.done, error: t.error, whepStatus: t.whepStatus, whepHeaders: t.whepHeaders, frames: t.frames,
      firstFrame: t.firstFrame, firstCurrentTime: t.firstCurrentTime, lastMeta: t.lastMeta, events: t.events,
      localCandidates: t.localCandidates, offerCandidates: t.offerCandidates, offerCodecs: t.offerCodecs,
      answerCandidates: t.answerCandidates, answerVideo: t.answerVideo, hasSession: t.sessionUrl !== null,
      ice: t.pc.iceConnectionState, conn: t.pc.connectionState };
  };

  aiv.snapshot = async function (i) {
    const t = aiv.tiles[i];
    const v = t.video;
    const q = v.getVideoPlaybackQuality ? v.getVideoPlaybackQuality() : null;
    const out = { t_ms: r1(performance.now() - t.t0), currentTime: v.currentTime, videoWidth: v.videoWidth, videoHeight: v.videoHeight,
      readyState: v.readyState, paused: v.paused, presented: t.frames, presentedFrames: t.lastMeta ? t.lastMeta.presentedFrames : null,
      quality: q ? { total: q.totalVideoFrames, dropped: q.droppedVideoFrames } : null, ice: t.pc.iceConnectionState,
      conn: t.pc.connectionState, inbound: null, codec: null, pair: null, local: null, remote: null, pairSource: null };
    const stats = await t.pc.getStats();
    let sel = null;
    stats.forEach((s) => { if (s.type === 'transport' && s.selectedCandidatePairId) sel = s.selectedCandidatePairId; });
    if (sel) out.pairSource = 'transport.selectedCandidatePairId';
    stats.forEach((s) => {
      if (s.type === 'inbound-rtp' && s.kind === 'video') out.inbound = pick(s, INBOUND);
      if (!sel && s.type === 'candidate-pair' && s.nominated && s.state === 'succeeded') { sel = s.id; out.pairSource = 'nominated+succeeded'; }
    });
    if (sel && stats.get(sel)) {
      const p = stats.get(sel);
      out.pair = pick(p, PAIR);
      out.local = pick(stats.get(p.localCandidateId), CAND);
      out.remote = pick(stats.get(p.remoteCandidateId), CAND);
    }
    if (out.inbound && out.inbound.codecId && stats.get(out.inbound.codecId)) {
      const c = stats.get(out.inbound.codecId);
      out.codec = { mimeType: c.mimeType, sdpFmtpLine: c.sdpFmtpLine, payloadType: c.payloadType, clockRate: c.clockRate };
    }
    return out;
  };

  aiv.allCandidates = async function (i) {
    const stats = await aiv.tiles[i].pc.getStats();
    const out = { local: [], remote: [], pairs: [] };
    stats.forEach((s) => {
      if (s.type === 'local-candidate') out.local.push(pick(s, CAND));
      if (s.type === 'remote-candidate') out.remote.push(pick(s, CAND));
      if (s.type === 'candidate-pair') out.pairs.push(Object.assign(pick(s, ['state', 'nominated', 'requestsSent', 'responsesReceived']),
        { local: pick(stats.get(s.localCandidateId), ['address', 'port', 'protocol', 'candidateType']),
          remote: pick(stats.get(s.remoteCandidateId), ['address', 'port', 'protocol', 'candidateType']) }));
    });
    return out;
  };

  aiv.stop = async function (i) {
    const t = aiv.tiles[i];
    let status = null;
    if (t.sessionUrl) {
      try { status = (await fetch(t.sessionUrl, { method: 'DELETE', headers: t.authHeaders, cache: 'no-store' })).status; }
      catch (err) { status = String(err); }
    }
    t.pc.close();
    t.video.srcObject = null;
    t.events.push({ t_ms: r1(performance.now() - t.t0), ev: 'stopped', detail: status });
    return status;
  };
})();
</script></body></html>
"""


# ---------------------------------------------------------------------------------------------------------------
# helpers


def is_loopback(ip: str) -> bool:
    return ip.startswith("127.") or ip == "::1"


def is_edge_label(label: str) -> bool:
    return label.startswith("msedge")


HARDENED_SWITCHES = ["--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1", "--disable-quic"]
HARDENED_FEATURES = ["WebRtcHideLocalIpsWithMdns"]

# MediaMTX 1.21.4 WebRTC settings that keep WHEP signalling and ICE on loopback (manifest section 2 ports).
WEBRTC_LOOPBACK = {
    "webrtc": True, "webrtcAddress": "127.0.0.1:8889", "webrtcEncryption": False,
    "webrtcAllowOrigins": ["http://127.0.0.1:8889"], "webrtcTrustedProxies": [],
    "webrtcLocalUDPAddress": "127.0.0.1:8189", "webrtcLocalTCPAddress": "",
    "webrtcIPsFromInterfaces": False, "webrtcIPsFromInterfacesList": [], "webrtcIPsFromInterfacesExcludeList": [],
    "webrtcAdditionalHosts": ["127.0.0.1"], "webrtcICEServers2": [],
}


def cloud_whep_config(*, log_file: Path, users: list[dict], paths: dict, log_level: str = "info",
                      rtsp_address: str = "127.0.0.1:8554", api_address: str = "127.0.0.1:9997",
                      metrics_address: str = "127.0.0.1:9998", webrtc: dict | None = None) -> dict:
    """Cloud MediaMTX for WHEP playback: RTSP 8554 (TCP only, Basic), WHEP on 127.0.0.1:8889 with ICE on UDP
    127.0.0.1:8189 only (WEBRTC_LOOPBACK, overridable), API 9997, metrics 9998, internal users; every other server off.
    Paths that pull an RTSP source use TCP (pathDefaults rtspTransport tcp from media_helpers.mediamtx_config)."""
    return mh.mediamtx_config(rtsp_address=rtsp_address, log_file=log_file, users=users, api_address=api_address,
                              metrics_address=metrics_address, rtsp_auth_methods=["basic"], paths=paths,
                              extra={"logLevel": log_level, **WEBRTC_LOOPBACK, **(webrtc or {})})


def firewall_rule_counts(log_dir: Path) -> dict:
    """Read-only Windows Firewall query (Get-NetFirewallApplicationFilter / Get-NetFirewallRule): rules whose program is
    under D:\\AI Vision, rules for msedge.exe, and the total rule count. Changes nothing."""
    ps = ("$a=@(Get-NetFirewallApplicationFilter | Where-Object Program -like '*AI Vision*'); "
          "$e=@(Get-NetFirewallApplicationFilter | Where-Object Program -like '*\\msedge.exe'); "
          "$t=@(Get-NetFirewallRule).Count; "
          "[pscustomobject]@{aiv=$a.Count; aiv_programs=@($a | ForEach-Object { $_.Program }); msedge=$e.Count; total=$t} | ConvertTo-Json -Compress")
    rc, so, se = mh.run_tool("firewall-query", ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps], log_dir, 120)
    try:
        import json as _json
        d = _json.loads(so.strip().splitlines()[-1])
        d["aiv_programs"] = sorted({str(x).lower() for x in (d.get("aiv_programs") or [])})
        return d
    except (ValueError, IndexError):
        return {"error": f"rc={rc} {se.strip()[-300:]}"}


def host_addresses() -> list[str]:
    """This PC's own non-loopback interface addresses (longest first), for redaction."""
    out = set()
    for addrs in psutil.net_if_addrs().values():
        for a in addrs:
            if a.family in (socket.AF_INET, socket.AF_INET6):
                ip = a.address.split("%")[0].lower()
                if ip and not is_loopback(ip) and ip not in ("0.0.0.0", "::"):
                    out.add(ip)
    return sorted(out, key=len, reverse=True)


def redact_host_addresses(text: str, addrs: list[str] | None = None) -> str:
    for ip in addrs if addrs is not None else host_addresses():
        text = text.replace(ip, "<host-ip>")
    return text


def redact_address(a: str | None) -> str:
    """A connection address as evidence may show it: loopback kept, anything else replaced by its kind."""
    if not a:
        return "(hidden by the browser)"
    if is_loopback(a):
        return a
    if a in ("0.0.0.0", "::"):
        return f"<any:{a}>"
    if a.endswith(".local"):
        return "<mdns>.local"
    return "<host-ipv6>" if ":" in a else "<host-ipv4>"


def redact_candidate(line: str) -> str:
    """An ICE candidate line with a non-loopback connection address replaced by its kind (<mdns>.local, <host-ipv4>,
    <host-ipv6>), so evidence never carries the PC's LAN or global addresses."""
    f = line.split(" ")
    if len(f) > 5:
        f[4] = redact_address(f[4])
    return " ".join(f)


def edge_exe() -> Path | None:
    return next((p for p in EDGE_EXE_CANDIDATES if p.is_file()), None)


def edge_file_version() -> str | None:
    """Installed Edge version from the folder next to msedge.exe (no process is started)."""
    exe = edge_exe()
    if exe is None:
        return None
    vers = sorted((d.name for d in exe.parent.iterdir() if d.is_dir() and d.name[:1].isdigit() and (d / "msedge.dll").exists()),
                  key=lambda s: [int(x) for x in s.split(".") if x.isdigit()])
    return vers[-1] if vers else None


def playwright_version() -> str | None:
    try:
        from importlib.metadata import version
        return version("playwright")
    except Exception:  # noqa: BLE001 - informational only
        return None


def playwright_default_disabled_features() -> list[str] | None:
    """Playwright's own --disable-features list, read from the installed driver bundle (chromiumSwitches.ts). Chromium
    keeps only the last --disable-features switch, so an extra feature has to be merged into this list (EdgeSession
    does that) or Playwright's defaults would be dropped."""
    try:
        import playwright
        src = (Path(playwright.__file__).parent / "driver" / "package" / "lib" / "coreBundle.js").read_text(encoding="utf-8", errors="replace")
        i = src.index("disabledFeatures = [")
        j = src.index("].filter(Boolean)", i)
        body = "\n".join(ln.split("//", 1)[0] for ln in src[i:j].splitlines())
        names = re.findall(r'"([A-Za-z0-9_]+)"', body)
        return names or None
    except (ValueError, OSError, ImportError):
        return None


def _label(p: psutil.Process) -> str:
    try:
        name = (p.name() or "").lower()
        if name == "node.exe":
            return "playwright-driver(node)"
        if name == "msedge.exe":
            cmd = p.cmdline()
            typ = next((a.split("=", 1)[1] for a in cmd if a.startswith("--type=")), None)
            sub = next((a.split("=", 1)[1] for a in cmd if a.startswith("--utility-sub-type=")), None)
            if typ is None:
                return "msedge:browser"
            return f"msedge:{typ}" + (f":{sub.split('.')[-1]}" if sub else "")
        if name == "identity_helper.exe":
            return "msedge:identity_helper"
        return f"other:{name}"
    except psutil.Error:
        return "gone"


def browser_tree(root_pid: int | None = None) -> dict[int, str]:
    """Descendants of this Python (the Playwright driver node.exe and the Edge tree it launched), excluding processes
    started through media_helpers (MediaMTX, FFmpeg) and their children; {pid: label}."""
    root_pid = root_pid or os.getpid()
    tracked: set[int] = set()
    for pr in list(mh._PROCS):
        tracked.add(pr.pid)
        try:
            tracked.update(c.pid for c in psutil.Process(pr.pid).children(recursive=True))
        except psutil.Error:
            pass
    out = {}
    try:
        kids = psutil.Process(root_pid).children(recursive=True)
    except psutil.Error:
        return out
    for k in kids:
        if k.pid in tracked:
            continue
        out[k.pid] = _label(k)
    return out


def tree_resources(pids: list[int]) -> dict:
    """Summed private bytes / working set of the given processes (missing ones skipped)."""
    priv = ws = 0
    n = 0
    for pid in pids:
        try:
            mi = psutil.Process(pid).memory_info()
            priv += getattr(mi, "private", 0)
            ws += mi.rss
            n += 1
        except psutil.Error:
            pass
    return {"processes": n, "private_mb": round(priv / 1048576, 1), "working_set_mb": round(ws / 1048576, 1)}


def whep_post_status(url: str, user: str | None = None, password: str | None = None, sdp: str = "v=0\r\n",
                     timeout: float = 10.0) -> dict:
    """POST an SDP body to a WHEP endpoint from Python; returns the HTTP status and the auth challenge (if any)."""
    req = urllib.request.Request(url, data=sdp.encode(), method="POST", headers={"Content-Type": "application/sdp"})
    if user is not None:
        req.add_header("Authorization", "Basic " + base64.b64encode(f"{user}:{password or ''}".encode()).decode())
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return {"status": r.status, "www_authenticate": r.headers.get("WWW-Authenticate")}
    except urllib.error.HTTPError as e:
        return {"status": e.code, "www_authenticate": e.headers.get("WWW-Authenticate")}
    except (urllib.error.URLError, OSError) as e:
        return {"status": None, "error": f"{type(e).__name__}: {e}"}


# ---------------------------------------------------------------------------------------------------------------
# socket sampling (any set of processes)


class NetSampler:
    """Samples psutil.net_connections every `interval` s for the processes returned by pids_fn() ({pid: label}); records
    every UDP socket and TCP listener (first-seen time) and every TCP remote endpoint per label. A socket that lives
    shorter than one interval can be missed; pair it with server-side evidence."""

    def __init__(self, pids_fn, interval: float = 0.2) -> None:
        self.pids_fn, self.interval = pids_fn, interval
        self.udp: dict[tuple[str, str], float] = {}
        self.listen: dict[tuple[str, str], float] = {}
        self.remote: dict[str, set[str]] = {}
        self.labels: set[str] = set()
        self.samples = self.errors = 0
        self.cost_ms: list[float] = []
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._t: threading.Thread | None = None
        self.t0 = 0.0

    def start(self) -> "NetSampler":
        self.t0 = time.monotonic()
        self._t = threading.Thread(target=self._run, daemon=True, name="net-sampler")
        self._t.start()
        return self

    def stop(self) -> None:
        self._stop.set()
        if self._t is not None:
            self._t.join(10)

    def _run(self) -> None:
        pids: dict[int, str] = {}
        last = 0.0
        while not self._stop.is_set():
            t = time.monotonic()
            if t - last > 1.0:
                try:
                    pids, last = dict(self.pids_fn()), t
                except Exception:  # noqa: BLE001 - keep sampling with the previous set
                    self.errors += 1
            try:
                conns = psutil.net_connections(kind="inet")
            except (psutil.Error, OSError):
                self.errors += 1
                self._stop.wait(self.interval)
                continue
            with self._lock:
                for c in conns:
                    lab = pids.get(c.pid)
                    if lab is None or not c.laddr:
                        continue
                    self.labels.add(lab)
                    la = f"{c.laddr.ip}:{c.laddr.port}"
                    ts = round(t - self.t0, 2)
                    if c.type == socket.SOCK_DGRAM:
                        self.udp.setdefault((lab, la), ts)
                    elif c.status == psutil.CONN_LISTEN:
                        self.listen.setdefault((lab, la), ts)
                    elif c.raddr:
                        self.remote.setdefault(lab, set()).add(f"{c.raddr.ip}:{c.raddr.port}")
                self.samples += 1
            self.cost_ms.append((time.monotonic() - t) * 1000)
            self._stop.wait(max(0.0, self.interval - (time.monotonic() - t)))

    def summary(self) -> dict:
        with self._lock:
            ms = sorted(self.cost_ms) or [0.0]
            udp_items, listen_items = sorted(self.udp.items()), sorted(self.listen.items())
            remote = {k: set(v) for k, v in self.remote.items()}
            labels, samples, errors = sorted(self.labels), self.samples, self.errors
        udp = [{"process": lab, "laddr": a, "first_seen_s": ts} for (lab, a), ts in udp_items]
        lst = [{"process": lab, "laddr": a, "first_seen_s": ts} for (lab, a), ts in listen_items]
        non_lb = [x for x in udp + lst if not is_loopback(x["laddr"].rsplit(":", 1)[0])]
        remote_non_lb = {k: sorted(a for a in v if not is_loopback(a.rsplit(":", 1)[0])) for k, v in sorted(remote.items())}
        return {"samples": samples, "errors": errors, "interval_s": self.interval,
                "span_s": round(time.monotonic() - self.t0, 1) if self.t0 else 0.0,
                "sample_cost_ms_p50": round(ms[len(ms) // 2], 1), "sample_cost_ms_max": round(ms[-1], 1),
                "processes_seen": labels, "udp_sockets": udp, "tcp_listeners": lst,
                "non_loopback_bound": non_lb,
                "tcp_remote": {k: sorted(v) for k, v in sorted(remote.items())},
                "tcp_remote_non_loopback": {k: v for k, v in remote_non_lb.items() if v}}


# ---------------------------------------------------------------------------------------------------------------
# Edge via Playwright


class EdgeSession:
    """Playwright's driver plus the installed Edge (channel msedge) and one page. Use as a context manager or call
    open()/close(). extra_args (and disable_features, merged into Playwright's own --disable-features list because
    Chromium keeps only the last such switch) are the only switches this code adds to Playwright's defaults; the
    browser's real command line is read back from the process so the evidence shows exactly what ran."""

    def __init__(self, extra_args: list[str] | tuple[str, ...] = (), disable_features: list[str] | tuple[str, ...] = (),
                 headless: bool = True, sandbox: bool = True, launch_timeout_s: float = 60.0,
                 viewport: tuple[int, int] = (1280, 720)) -> None:
        self.extra_args, self.disable_features = list(extra_args), list(disable_features)
        self.headless, self.sandbox = headless, sandbox
        self.launch_timeout_s, self.viewport = launch_timeout_s, viewport
        self.pw = self.browser = self.context = self.page = None
        self.version: str | None = None
        self.seen: dict[int, tuple[str, float]] = {}  # pid -> (label, create_time)
        self.console: list[str] = []
        self.launch_s: float | None = None
        self.browser_cmdline: list[str] = []
        self.profile_dir: str | None = None
        self.launch_args: list[str] = []
        self.ignored_default_args: list[str] = []
        self.feature_merge: str | None = None

    def _build_args(self) -> None:
        self.launch_args = list(self.extra_args)
        self.ignored_default_args = []
        if self.disable_features:
            defaults = playwright_default_disabled_features()
            if defaults:
                self.ignored_default_args = ["--disable-features=" + ",".join(defaults)]
                self.launch_args.append("--disable-features=" + ",".join(defaults + [f for f in self.disable_features if f not in defaults]))
                self.feature_merge = "merged into Playwright's default list (that default switch is replaced)"
            else:
                self.launch_args.append("--disable-features=" + ",".join(self.disable_features))
                self.feature_merge = "Playwright defaults not found: appended as a second switch (Chromium uses the last one)"

    def open(self) -> "EdgeSession":
        from playwright.sync_api import sync_playwright
        self._build_args()
        t = time.monotonic()
        self.pw = sync_playwright().start()
        kw = {"ignore_default_args": self.ignored_default_args} if self.ignored_default_args else {}
        self.browser = self.pw.chromium.launch(channel="msedge", headless=self.headless, args=self.launch_args,
                                               chromium_sandbox=self.sandbox, timeout=self.launch_timeout_s * 1000, **kw)
        self.context = self.browser.new_context(viewport={"width": self.viewport[0], "height": self.viewport[1]})
        self.page = self.context.new_page()
        self.page.on("console", lambda m: self.console.append(f"{m.type}: {m.text}"[:400]) if len(self.console) < 200 else None)
        self.page.on("pageerror", lambda e: self.console.append(f"pageerror: {e}"[:400]) if len(self.console) < 200 else None)
        self.launch_s = round(time.monotonic() - t, 3)
        self.version = self.browser.version
        self.refresh_tree()
        for pid, (lab, _) in self.seen.items():
            if lab == "msedge:browser":
                try:
                    self.browser_cmdline = psutil.Process(pid).cmdline()
                except psutil.Error:
                    pass
        self.profile_dir = next((a.split("=", 1)[1].strip('"') for a in self.browser_cmdline if a.startswith("--user-data-dir=")), None)
        return self

    def __enter__(self) -> "EdgeSession":
        return self.open()

    def __exit__(self, *exc) -> None:
        self.close()

    def refresh_tree(self) -> dict[int, str]:
        cur = browser_tree()
        for pid, lab in cur.items():
            if pid not in self.seen:
                try:
                    self.seen[pid] = (lab, psutil.Process(pid).create_time())
                except psutil.Error:
                    pass
        return cur

    def pids(self) -> dict[int, str]:
        """Live processes of this session's tree (for samplers); {pid: label}."""
        return self.refresh_tree()

    def resources(self) -> dict:
        cur = self.refresh_tree()
        out = tree_resources(list(cur))
        out["by_label"] = {}
        for pid, lab in cur.items():
            k = lab if lab not in out["by_label"] else f"{lab}#{pid}"
            out["by_label"][k] = tree_resources([pid])["private_mb"]
        return out

    def cpu_seconds(self) -> float:
        tot = 0.0
        for pid in self.refresh_tree():
            try:
                c = psutil.Process(pid).cpu_times()
                tot += c.user + c.system
            except psutil.Error:
                pass
        return tot

    def switches_added(self) -> list[str]:
        """Switches on the browser's real command line that this code added (launch_args), as read back."""
        return [a for a in self.browser_cmdline if a in self.launch_args]

    def disable_features_switches(self) -> list[str]:
        return [a for a in self.browser_cmdline if a.startswith("--disable-features=")]

    def close(self) -> dict:
        """Close context, browser and driver; then report (and kill) any process of the tree that survived, and whether
        Playwright's temporary profile folder was removed."""
        report: dict = {"errors": []}
        for name, fn in (("context", lambda: self.context and self.context.close()), ("browser", lambda: self.browser and self.browser.close()),
                         ("driver", lambda: self.pw and self.pw.stop())):
            try:
                fn()
            except Exception as e:  # noqa: BLE001 - recorded
                report["errors"].append(f"{name}: {type(e).__name__}: {str(e)[:200]}")
        self.pw = self.browser = self.context = self.page = None
        end = time.monotonic() + 15
        alive: list[int] = []
        while time.monotonic() < end:
            alive = [pid for pid, (_, ct) in self.seen.items() if _same_process(pid, ct)]
            if not alive:
                break
            time.sleep(0.25)
        killed = []
        for pid in alive:
            try:
                psutil.Process(pid).kill()
                killed.append(f"{self.seen[pid][0]} pid={pid}")
            except psutil.Error:
                pass
        report["processes_tracked"] = len(self.seen)
        report["labels_tracked"] = sorted({lab for lab, _ in self.seen.values()})
        report["left_after_close_killed"] = killed
        if self.profile_dir:
            time.sleep(0.5)
            report["temp_profile_removed"] = not Path(self.profile_dir).exists()
            report["temp_profile_parent"] = str(Path(self.profile_dir).parent)
        return report


def _same_process(pid: int, create_time: float) -> bool:
    try:
        return abs(psutil.Process(pid).create_time() - create_time) < 0.01
    except psutil.Error:
        return False


def edge_leftovers() -> list[str]:
    """msedge.exe processes whose command line carries a Playwright temporary profile (should be none after close)."""
    out = []
    for p in psutil.process_iter(["name", "pid"]):
        try:
            if (p.info["name"] or "").lower() == "msedge.exe" and any(PROFILE_PREFIX in a for a in p.cmdline()):
                out.append(f"msedge.exe pid={p.info['pid']}")
        except psutil.Error:
            pass
    return out


# ---------------------------------------------------------------------------------------------------------------
# driving one tile


def open_client_page(page, origin: str, path: str = "/") -> dict:
    """Navigate to origin+path (a real response from the WebRTC server, so the document's origin and IP address space are
    the WHEP endpoint's), then replace the document with WHEP_PAGE; set_content keeps the URL and so the origin."""
    t = time.monotonic()
    resp = page.goto(origin.rstrip("/") + path, wait_until="domcontentloaded", timeout=20000)
    page.set_content(WHEP_PAGE, wait_until="domcontentloaded", timeout=20000)
    info = page.evaluate("() => ({origin: location.origin, href: location.href, ua: navigator.userAgent, "
                         "rvfc: window.aivWhep.rvfcSupported, secureContext: window.isSecureContext})")
    info["navigation_status"] = resp.status if resp else None
    info["open_s"] = round(time.monotonic() - t, 3)
    return info


def start_tile(page, url: str, user: str | None = None, password: str | None = None, gather_timeout_ms: int = 3000) -> int:
    return page.evaluate("(c) => window.aivWhep.start(c)", {"url": url, "user": user, "pass": password, "gatherTimeoutMs": gather_timeout_ms})


def tile_state(page, i: int) -> dict:
    return page.evaluate("(i) => window.aivWhep.state(i)", i)


def snapshot(page, i: int) -> dict:
    return page.evaluate("(i) => window.aivWhep.snapshot(i)", i)


def all_candidates(page, i: int) -> dict:
    return page.evaluate("(i) => window.aivWhep.allCandidates(i)", i)


def stop_tile(page, i: int):
    return page.evaluate("(i) => window.aivWhep.stop(i)", i)


def wait_first_frame(page, i: int, timeout_s: float = 15.0, poll_s: float = 0.05, rvfc: bool = True) -> dict:
    """Poll the tile until its first presented frame (requestVideoFrameCallback; with rvfc=False currentTime > 0 is
    enough), an error, or timeout_s. Returns the state plus python_wait_s (Python-side wall time of the wait)."""
    t = time.monotonic()
    st: dict = {}
    while time.monotonic() - t < timeout_s:
        st = tile_state(page, i)
        if st.get("firstFrame") or (not rvfc and st.get("firstCurrentTime")) or st.get("error"):
            break
        time.sleep(poll_s)
    st["python_wait_s"] = round(time.monotonic() - t, 3)
    st["timed_out"] = not (st.get("firstFrame") or (not rvfc and st.get("firstCurrentTime"))) and not st.get("error")
    return st


def milestones(state: dict) -> dict:
    """First time (ms since start()) of each step of the WHEP start-up, from the tile's event timeline."""
    want = {"offer-set": "offer_set_ms", "gathered": "ice_gathering_done_ms", "whep-post": "whep_answer_ms", "answer-set": "answer_set_ms",
            "ice:connected": "ice_connected_ms", "pc:connected": "pc_connected_ms", "track": "track_ms", "video:loadeddata": "loadeddata_ms",
            "first-frame": "first_frame_ms", "currentTime>0": "currentTime_gt0_ms", "video:playing": "playing_ms"}
    out = {v: None for v in want.values()}
    for e in state.get("events") or []:
        k = want.get(e["ev"])
        if k and out[k] is None:
            out[k] = e["t_ms"]
    return out


def watch(page, i: int, seconds: float, every_s: float = 1.0, on_sample=None) -> list[dict]:
    """Sample snapshot(i) every every_s seconds for `seconds` (first sample at t=0); each sample gets py_t (s since the
    watch began). on_sample(sample) is called after each sample (e.g. to sample process memory)."""
    out = []
    t0 = time.monotonic()
    k = 0
    while True:
        target = t0 + k * every_s
        delay = target - time.monotonic()
        if delay > 0:
            time.sleep(delay)
        s = snapshot(page, i)
        s["py_t"] = round(time.monotonic() - t0, 3)
        if on_sample:
            on_sample(s)
        out.append(s)
        k += 1
        if k * every_s > seconds + 1e-6:
            return out


def summarise_watch(samples: list[dict], nominal_fps: float, expect_size: tuple[int, int]) -> dict:
    """Frames decoded over the watch window, currentTime advance, longest interval without a newly decoded frame, sizes
    seen, frame rates and the ICE pair(s) used."""
    if len(samples) < 2:
        return {"samples": len(samples)}
    first, last = samples[0], samples[-1]

    def dec(s):
        return (s.get("inbound") or {}).get("framesDecoded")
    window = last["py_t"] - first["py_t"]
    d0, d1 = dec(first), dec(last)
    decoded = (d1 - d0) if d0 is not None and d1 is not None else None
    stall = 0.0
    last_change = first["py_t"]
    prev = d0
    ct_back = 0
    for a, b in zip(samples, samples[1:]):
        if b["currentTime"] < a["currentTime"]:
            ct_back += 1
    for s in samples[1:]:
        cur = dec(s)
        if cur is not None and prev is not None and cur > prev:
            stall = max(stall, s["py_t"] - last_change)
            last_change = s["py_t"]
        prev = cur if cur is not None else prev
    stall = max(stall, last["py_t"] - last_change)
    sizes = sorted({f"{s['videoWidth']}x{s['videoHeight']}" for s in samples})
    pairs = sorted({f"{(s.get('local') or {}).get('protocol')} {(s.get('local') or {}).get('address')}:{(s.get('local') or {}).get('port')}"
                    f" ({(s.get('local') or {}).get('candidateType')}) <-> {(s.get('remote') or {}).get('address')}:"
                    f"{(s.get('remote') or {}).get('port')} ({(s.get('remote') or {}).get('candidateType')})" for s in samples if s.get("pair")})
    lost = (last.get("inbound") or {}).get("packetsLost")
    out = {"samples": len(samples), "window_s": round(window, 3), "frames_decoded_in_window": decoded,
           "expected_frames": round(window * nominal_fps), "decoded_fps": round(decoded / window, 3) if decoded is not None and window > 0 else None,
           "presented_in_window": last["presented"] - first["presented"],
           "currentTime_start": round(first["currentTime"], 3), "currentTime_end": round(last["currentTime"], 3),
           "currentTime_advance_s": round(last["currentTime"] - first["currentTime"], 3), "currentTime_went_back": ct_back,
           "longest_interval_without_new_decoded_frame_s": round(stall, 3), "sizes_seen": sizes,
           "size_ok_every_sample": all((s["videoWidth"], s["videoHeight"]) == tuple(expect_size) for s in samples),
           "frames_dropped": (last.get("inbound") or {}).get("framesDropped"), "packets_lost": lost,
           "freeze_count": (last.get("inbound") or {}).get("freezeCount"), "ice_pairs_seen": pairs,
           "ice_states": sorted({s["ice"] for s in samples}), "conn_states": sorted({s["conn"] for s in samples}),
           "decoder": (last.get("inbound") or {}).get("decoderImplementation"), "codec": last.get("codec"),
           "quality_last": last.get("quality")}
    tdd = (last.get("inbound") or {}).get("totalDecodeTime")
    if tdd is not None and d1:
        out["mean_decode_ms"] = round(tdd * 1000 / d1, 2)
    jb, jbe = (last.get("inbound") or {}).get("jitterBufferDelay"), (last.get("inbound") or {}).get("jitterBufferEmittedCount")
    if jb is not None and jbe:
        out["mean_jitter_buffer_ms"] = round(jb * 1000 / jbe, 1)
    return out
