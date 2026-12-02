// Unit checks of the web app's security-relevant pure helpers, run by test_web_units.py with the installed Node
// (TypeScript type stripping, no build, no extra packages):
//   node lib_checks.mjs <frontend/apps/web/lib>
// lib/api.ts safeNext (the login next= target), lib/whep.ts whepResourceUrl (where the view ticket may be sent),
// lib/clock.ts (server time from the Date header), lib/events.ts, lib/zone.ts and lib/reconnect.ts (the live player's
// backoff, give-up and retry decisions, and the viewer-session create wait that deletes a late answer). Prints one line
// per check and exits 1 when any check fails.
import { registerHooks } from "node:module";
import { pathToFileURL } from "node:url";

// the app imports its own modules without an extension ("./clock"), as the bundler allows
registerHooks({
  resolve(specifier, context, nextResolve) {
    if ((specifier.startsWith("./") || specifier.startsWith("../")) && !/\.[cm]?[jt]sx?$/.test(specifier)) {
      try {
        return nextResolve(`${specifier}.ts`, context);
      } catch {
        // fall through to the plain specifier
      }
    }
    return nextResolve(specifier, context);
  },
});

const libDir = process.argv[2];
if (!libDir) {
  console.error("usage: node lib_checks.mjs <frontend/apps/web/lib>");
  process.exit(2);
}
const load = (name) => import(pathToFileURL(`${libDir}/${name}`).href);
const { safeNext, loginHref } = await load("api.ts");
const { whepResourceUrl } = await load("whep.ts");
const clock = await load("clock.ts");

let failed = 0;
function check(ok, label) {
  if (!ok) failed++;
  console.log(`${ok ? "ok  " : "FAIL"} ${label}`);
}

// ---------------------------------------------------------------- safeNext
const APP = "http://localhost:3100";
const BS = "\\";
const hostile = [
  "//evil.example/x",
  "///evil.example/x",
  "/..//evil.example/x",
  "/.//evil.example/x",
  "/%2e%2e//evil.example/x",
  "/%2E%2E//evil.example/x",
  "/%2e//evil.example/x",
  "/a/..//evil.example/x",
  "/a/b/../..//evil.example/x",
  "/./%2e%2e//evil.example/p?q=1#h",
  `/..${BS}/evil.example/x`,
  `/${BS}evil.example/x`,
  `/${BS}${BS}evil.example/x`,
  "/\t/evil.example/x",
  "/\n/evil.example/x",
  "/\r\n/evil.example/x",
  "/ /evil.example/x",
  "https://evil.example/x",
  "http:evil.example",
  "javascript:alert(1)",
  "evil.example",
  "",
  null,
  undefined,
];
for (const value of hostile) {
  const out = safeNext(value);
  check(out === "/dashboard", `safeNext(${JSON.stringify(value)}) -> ${JSON.stringify(out)} falls back`);
}
// pages that must not be a target, also when reached through dot segments
for (const value of ["/login", "/login?next=/cameras", "/sites/../login", "/%2e%2e/login", "/register", "/register/complete?token=x"]) {
  const out = safeNext(value);
  check(out === "/dashboard", `safeNext(${JSON.stringify(value)}) -> ${JSON.stringify(out)} falls back`);
}
const allowed = [
  ["/cameras", "/cameras"],
  ["/edges/pair?site=8a6e0b9c", "/edges/pair?site=8a6e0b9c"],
  ["/cameras/1#live", "/cameras/1#live"],
  ["/a/../sites", "/sites"],
  ["/..%2f/evil.example", "/..%2f/evil.example"], // an encoded slash stays one path segment on this site
];
for (const [value, expected] of allowed) {
  const out = safeNext(value);
  check(out === expected, `safeNext(${JSON.stringify(value)}) -> ${JSON.stringify(out)} (expected ${expected})`);
}
// whatever comes back, it is a path on this origin: never a scheme, never a host
for (const value of [...hostile, ...allowed.map((a) => a[0])]) {
  const out = safeNext(value);
  const ok = out.startsWith("/") && !out.startsWith("//") && new URL(out, APP).origin === APP;
  check(ok, `safeNext(${JSON.stringify(value)}) stays on ${APP}`);
}
check(loginHref("/..//evil.example/x") === "/login", "loginHref drops a hostile return path");
check(loginHref("/cameras?x=1") === "/login?next=%2Fcameras%3Fx%3D1", "loginHref keeps a same-origin return path");

// ---------------------------------------------------------------- whepResourceUrl
const PAGE = `${APP}/cameras/1`;
check(
  whepResourceUrl("/media/abc/whep", "/abc/whep/0f6c", PAGE) === `${APP}/media/abc/whep/0f6c`,
  "root-relative Location keeps the /media prefix",
);
check(
  whepResourceUrl("/media/abc/whep", "/media/abc/whep/0f6c", PAGE) === `${APP}/media/abc/whep/0f6c`,
  "prefixed Location is used as is",
);
check(
  whepResourceUrl("/media/abc/whep", `${APP}/media/abc/whep/0f6c`, PAGE) === `${APP}/media/abc/whep/0f6c`,
  "absolute same-origin Location is accepted",
);
for (const location of [
  "https://evil.example/abc/whep/0f6c",
  "//evil.example/abc/whep/0f6c",
  `/${BS}evil.example/abc/whep/0f6c`,
  "http://127.0.0.1:8889/abc/whep/0f6c",
  `http://user:pw@localhost:3100/media/abc/whep/0f6c`,
]) {
  check(whepResourceUrl("/media/abc/whep", location, PAGE) === null, `Location ${JSON.stringify(location)} is refused`);
}

// ---------------------------------------------------------------- clock
const AHEAD_MS = 20 * 60 * 1000; // the server is 20 minutes ahead of this client (or the client 20 minutes behind)
clock.noteServerDate(new Date(Date.now() + AHEAD_MS).toUTCString());
const skew = clock.serverNow() - Date.now();
check(Math.abs(skew - AHEAD_MS) < 2000, `serverNow follows the Date header (skew ${skew} ms)`);
const expires = new Date(Date.now() + AHEAD_MS + 12 * 60 * 1000).toISOString(); // a 12-minute ticket in server time
const left = clock.msUntil(expires);
check(Math.abs(left - 12 * 60 * 1000) < 2000, `msUntil measures in server time (${left} ms left)`);
clock.noteServerDate("not a date");
check(Math.abs(clock.serverNow() - Date.now() - AHEAD_MS) < 2000, "a malformed Date header is ignored");
clock.noteServerDate(new Date(Date.now() - 5 * 60 * 1000).toUTCString()); // the server clock was corrected
check(Math.abs(clock.serverNow() - Date.now() + 5 * 60 * 1000) < 2000, "a corrected server clock replaces the old offset");

// ---------------------------------------------------------------- events list: ordering, refresh, paging
const events = await load("events.ts");
const { randomUUID } = await import("node:crypto");

/** An ISO time with microseconds, as the API sends it ("...T09:00:16.123456+00:00"). */
function iso(us) {
  return `${new Date(Math.floor(us / 1000)).toISOString().slice(0, 23)}${String(us % 1000).padStart(3, "0")}+00:00`;
}
const T0 = Date.parse("2026-12-02T09:00:00Z") * 1000;
function ev(us, status = "open") {
  return { id: randomUUID(), occurred_at: iso(us), status, _us: us, camera_name: "Gate", type: "person_detected" };
}
/** Reference order, written independently of lib/events.ts: microseconds descending, then id descending. */
const refOrder = (a, b) => (a._us !== b._us ? b._us - a._us : a.id < b.id ? 1 : a.id > b.id ? -1 : 0);
/** GET /events over an in-memory table: newest first, optional status filter, exact (occurred_at, id) cursor. */
function apiOver(db, status) {
  const calls = [];
  const fetchPage = async (after, limit) => {
    calls.push({ after: after?.id ?? null, limit });
    return db
      .filter((e) => !status || e.status === status)
      .filter((e) => !after || refOrder(e, after) > 0)
      .sort(refOrder)
      .slice(0, limit)
      .map((e) => ({ ...e }));
  };
  return { fetchPage, calls };
}
const ids = (rows) => rows.map((e) => e.id).join(",");
const expected = (db, status) =>
  db
    .filter((e) => !status || e.status === status)
    .sort(refOrder)
    .map((e) => ({ ...e }));
async function loadMore(fetchPage, rows, pageSize) {
  const page = await fetchPage(rows[rows.length - 1], pageSize);
  return { items: events.appendPage(rows, page), endReached: page.length < pageSize };
}

check(
  events.timeKey("2026-12-02T09:00:16.123789+00:00") - events.timeKey("2026-12-02T09:00:16.123456+00:00") === 333,
  "timeKey keeps the microseconds that Date.parse drops",
);
check(
  events.timeKey("2026-12-02T14:30:16.5+05:30") === events.timeKey("2026-12-02T09:00:16.500000Z"),
  "timeKey reads UTC offsets",
);
check(
  events.timeKey("2026-12-02T09:00:16+00:00") === Date.parse("2026-12-02T09:00:16Z") * 1000,
  "timeKey reads a time without a fraction",
);
{
  const sample = Array.from({ length: 300 }, (_, i) => ev(T0 + Math.floor(i / 4) * 137));
  const mine = [...sample].sort(events.apiOrder).map((e) => e.id);
  const ref = [...sample].sort(refOrder).map((e) => e.id);
  check(mine.join() === ref.join(), "apiOrder matches the API's order (microseconds, then id), equal times included");
}

// EV-GAP-1: the whole list (10) is shown, 60 newer events arrive while the tab is hidden, then the tab is visible
{
  const db = Array.from({ length: 10 }, (_, i) => ev(T0 + i * 1000));
  const { fetchPage } = apiOver(db);
  let rows = await events.refetchFeed(fetchPage, [], { pageSize: 50, maxItems: 1000, extended: false });
  check(rows.items.length === 10 && rows.endReached, "first load: 10 events, the whole list");
  for (let i = 0; i < 60; i++) db.push(ev(T0 + 100000 + i * 1000));
  rows = await events.refetchFeed(fetchPage, rows.items, { pageSize: 50, maxItems: 1000, extended: false });
  check(
    ids(rows.items) === ids(expected(db).slice(0, 50)) && !rows.endReached,
    "after 60 new events the refresh shows the newest 50 and offers Load more (no stale tail, no gap)",
  );
  rows = await loadMore(fetchPage, rows.items, 50);
  check(ids(rows.items) === ids(expected(db)) && rows.endReached, "Load more then reaches every event: 70 of 70");
}

// an extended list ("Load more" used) keeps its rows, and new events and changed statuses show, with no gap
{
  const db = Array.from({ length: 400 }, (_, i) => ev(T0 + i * 1000));
  const { fetchPage, calls } = apiOver(db, "open");
  let rows = await events.refetchFeed(fetchPage, [], { pageSize: 50, maxItems: 1000, extended: false });
  rows = await loadMore(fetchPage, rows.items, 50);
  rows = await loadMore(fetchPage, rows.items, 50);
  check(rows.items.length === 150 && !rows.endReached, "two Load more pages: 150 rows");
  const shown = rows.items;
  const floor = shown[shown.length - 1];
  for (let i = 0; i < 30; i++) db.push(ev(T0 + 1000000 + i * 1000));
  const changed = [shown[3].id, shown[100].id, floor.id]; // acknowledged by someone else, one of them the oldest row
  for (const e of db) if (changed.includes(e.id)) e.status = "acknowledged";
  calls.length = 0;
  rows = await events.refetchFeed(fetchPage, shown, { pageSize: 50, maxItems: 1000, extended: true });
  const want = expected(db, "open").filter((e) => refOrder(e, floor) <= 0);
  check(ids(rows.items) === ids(want), "refresh of an extended list: every row down to the oldest shown is current");
  check(rows.items.length === 177 && !rows.endReached, `30 new rows on top, 3 acknowledged rows gone (${rows.items.length})`);
  check(!rows.items.some((e) => changed.includes(e.id)), "rows that left the Open filter are gone, also below page 1");
  check(calls.length === 1 && calls[0].limit === events.MAX_PAGE, "one request of the largest page covers 180 rows");
  rows = await loadMore(fetchPage, rows.items, 50);
  check(ids(rows.items) === ids(expected(db, "open").slice(0, 227)), "Load more continues right after the refreshed rows");
}

// equal occurred_at on a page boundary: the exact cursor neither skips nor repeats
{
  const db = Array.from({ length: 160 }, (_, i) => ev(T0 + Math.floor(i / 3) * 1000));
  const { fetchPage } = apiOver(db);
  let rows = await events.refetchFeed(fetchPage, [], { pageSize: 50, maxItems: 1000, extended: false });
  while (!rows.endReached) rows = await loadMore(fetchPage, rows.items, 50);
  check(ids(rows.items) === ids(expected(db)), "paging through triples of equal times returns all 160 events once");
  const refreshed = await events.refetchFeed(fetchPage, rows.items, { pageSize: 50, maxItems: 1000, extended: true });
  check(ids(refreshed.items) === ids(expected(db)) && refreshed.endReached, "and a refresh keeps all 160 of them");
}

// at most maxItems rows; a server that ignores the cursor cannot make the refresh loop
{
  const db = Array.from({ length: 1500 }, (_, i) => ev(T0 + i * 1000));
  const { fetchPage } = apiOver(db);
  const shown = expected(db).slice(0, 1200);
  const rows = await events.refetchFeed(fetchPage, shown, { pageSize: 50, maxItems: 1000, extended: true });
  check(rows.items.length === 1000 && !rows.endReached, "an extended refresh keeps at most maxItems rows");
  let n = 0;
  const stuck = async (_after, limit) => {
    n++;
    return expected(db).slice(0, limit);
  };
  const out = await events.refetchFeed(stuck, shown, { pageSize: 50, maxItems: 1000, extended: true });
  check(n <= 2 && out.items.length === 200, `a cursor-ignoring server ends the refresh (${n} requests)`);
}

// ---------------------------------------------------------------- request timeout (background polls)
{
  const { api, timeoutSignal } = await load("api.ts");
  const realFetch = globalThis.fetch;
  // a server that never answers: the request settles only through its signal
  globalThis.fetch = (_url, init) =>
    new Promise((_resolve, reject) => {
      init.signal?.addEventListener("abort", () => reject(init.signal.reason));
    });
  try {
    const t = timeoutSignal(undefined, 50);
    const started = Date.now();
    const err = await api.listEvents({}, t.signal).then(
      () => null,
      (e) => e,
    );
    t.dispose();
    check(err?.code === "timeout" && Date.now() - started < 2000, `a hanging request ends as ApiError timeout (${err?.code})`);
    const parent = new AbortController();
    const t2 = timeoutSignal(parent.signal, 10000);
    const pending = api.listEvents({}, t2.signal).then(
      () => null,
      (e) => e,
    );
    parent.abort();
    const aborted = await pending;
    t2.dispose();
    check(aborted?.name === "AbortError", `the caller's own abort stays an AbortError (${aborted?.name})`);
  } finally {
    globalThis.fetch = realFetch;
  }
}

// ---------------------------------------------------------------- zone geometry
const zone = await load("zone.ts");
const crossing = {
  "bow-tie (corners clicked in Z order)": [
    [0.1, 0.1],
    [0.9, 0.1],
    [0.1, 0.9],
    [0.9, 0.9],
  ],
  "uneven bow-tie with a large area": [
    [0.1, 0.1],
    [0.9, 0.1],
    [0.2, 0.9],
    [0.9, 0.5],
  ],
  pentagram: [
    [0.5, 0.1],
    [0.73511, 0.82361],
    [0.11958, 0.37639],
    [0.88042, 0.37639],
    [0.26489, 0.82361],
  ],
  "a corner lying on another edge": [
    [0.1, 0.1],
    [0.9, 0.1],
    [0.9, 0.9],
    [0.5, 0.1],
    [0.1, 0.9],
  ],
  "the same corner twice": [
    [0.1, 0.1],
    [0.5, 0.5],
    [0.9, 0.1],
    [0.9, 0.9],
    [0.5, 0.5],
    [0.1, 0.9],
  ],
};
for (const [name, pts] of Object.entries(crossing)) {
  check(zone.zoneProblem(pts) === zone.ZONE_CROSSING_MESSAGE, `zone "${name}" is refused: edges cross`);
}
const simple = {
  triangle: [
    [0.2, 0.2],
    [0.8, 0.2],
    [0.5, 0.8],
  ],
  rectangle: [
    [0.1, 0.1],
    [0.9, 0.1],
    [0.9, 0.9],
    [0.1, 0.9],
  ],
  "concave L shape": [
    [0.1, 0.1],
    [0.5, 0.1],
    [0.5, 0.5],
    [0.9, 0.5],
    [0.9, 0.9],
    [0.1, 0.9],
  ],
  "a point halfway along an edge": [
    [0.1, 0.1],
    [0.9, 0.1],
    [0.9, 0.9],
    [0.1, 0.9],
    [0.1, 0.5],
  ],
};
for (const [name, pts] of Object.entries(simple)) {
  check(zone.zoneProblem(pts) === undefined, `zone "${name}" is valid`);
}
{
  // "Add point" alone (keyboard): three presses give a valid zone, and every later press keeps it valid
  let pts = [];
  let ok = true;
  for (let n = 1; n <= zone.ZONE_MAX_POINTS; n++) {
    const { index, point } = zone.nextKeyboardPoint(pts);
    pts = [...pts.slice(0, index), point, ...pts.slice(index)];
    if (n >= 3 && zone.zoneProblem(pts) !== undefined) ok = false;
  }
  const distinct = new Set(pts.map((p) => p.join())).size === pts.length;
  check(ok && distinct, `Add point x32 from nothing: valid from the third point on, no stacked points`);
  let rect = simple.rectangle;
  for (let n = rect.length; n < zone.ZONE_MAX_POINTS; n++) {
    const { index, point } = zone.nextKeyboardPoint(rect);
    rect = [...rect.slice(0, index), point, ...rect.slice(index)];
  }
  check(
    zone.zoneProblem(rect) === undefined && Math.abs(zone.polygonArea(rect) - 0.64) < 1e-9,
    "Add point on a drawn zone keeps its shape and validity up to 32 points",
  );
}
check(
  zone.moduleUsesZone("restricted_zone_intrusion") && zone.moduleUsesZone("person_detection"),
  "both modules offer a zone (the AI worker applies it to both)",
);
check(
  zone.moduleNeedsZone("restricted_zone_intrusion") && !zone.moduleNeedsZone("person_detection"),
  "only restricted zone intrusion needs a zone; person detection without one covers the whole frame",
);
check(!zone.moduleUsesZone("something_else"), "an unknown module offers no zone");

// ---------------------------------------------------------------- live player auto-reconnect (lib/reconnect.ts)
const rc = await load("reconnect.ts");
{
  const mid = () => 0.5;
  const delays = Array.from({ length: 8 }, (_, n) => rc.backoffDelay(n, mid));
  check(
    delays.join() === "1000,2000,4000,8000,16000,30000,30000,30000",
    `backoff doubles from 1 s and stops at 30 s (${delays.join()})`,
  );
  check(rc.backoffDelay(0, () => 0) === 800 && rc.backoffDelay(0, () => 0.999999) === 1200, "jitter spreads by ±20 %");
  check(
    rc.backoffDelay(9, () => 0.999999) === 30000 && rc.backoffDelay(9, () => 0) === 24000,
    "a jittered delay never exceeds the 30 s cap",
  );
  const huge = [1e6, Number.POSITIVE_INFINITY].map((n) => rc.backoffDelay(n, mid));
  check(huge.every((d) => d === 30000), `very many failures still give 30 s (${huge.join()})`);
  const odd = [-1, Number.NaN, 0.5].map((n) => rc.backoffDelay(n, mid));
  check(odd.every((d) => d === 1000), `a negative or broken failure count starts at 1 s (${odd.join()})`);
  check(rc.backoffDelay(2, () => 7) === 4800 && rc.backoffDelay(2, () => Number.NaN) === 3200, "a broken random source is clamped");
  const spread = new Set();
  let inRange = true;
  for (let i = 0; i < 500; i++) {
    const d = rc.backoffDelay(3);
    spread.add(d);
    if (d < 6400 || d > 9600) inRange = false;
  }
  check(inRange && spread.size > 50, `real jitter stays within 6.4..9.6 s at the 4th retry (${spread.size} values)`);
}
{
  // a camera that never comes back: retries with growing delays, then give up after about two minutes
  let now = 0;
  const budget = new rc.RetryBudget(() => now);
  const ATTEMPT_MS = 700; // each attempt takes a while to fail (create + offer + 404)
  const waits = [];
  let delay = budget.next(() => 0.5);
  while (delay !== null && waits.length < 100) {
    waits.push(delay);
    now += delay + ATTEMPT_MS;
    delay = budget.next(() => 0.5);
  }
  check(waits.length < 100 && delay === null, `continuous failure gives up (${waits.length} retries)`);
  check(
    now >= rc.RECONNECT_GIVE_UP_MS && now <= rc.RECONNECT_GIVE_UP_MS + ATTEMPT_MS,
    `after two minutes, once the attempt due at the two-minute mark has failed (${now} ms)`,
  );
  check(
    waits.slice(0, 6).join() === "1000,2000,4000,8000,16000,30000" && waits.every((w) => w <= 30000),
    `with capped exponential waits (${waits.join()})`,
  );
  // the video plays again: the next drop starts from the shortest delay with a fresh two minutes
  budget.reset();
  check(budget.failures === 0 && budget.next(() => 0.5) === 1000, "after playing again the next drop retries after 1 s");
  now += rc.RECONNECT_GIVE_UP_MS - 1;
  check(budget.next(() => 0.5) === 1, "one millisecond before the two minutes: one last attempt, at the two-minute mark");
  now += 1;
  check(budget.next(() => 0.5) === null, "at two minutes of continuous failure it gives up");
}
{
  // RC-2: no attempt is ever scheduled later than two minutes after the drop, whatever the jitter and however long
  // each attempt takes to fail (a 30 s backoff that would end past the two minutes is cut to the time left)
  let latest = Number.NEGATIVE_INFINITY;
  let latestCase = "";
  let allGaveUp = true;
  for (const attemptMs of [0, 700, 5000, 15000, 29000]) {
    for (const r of [0, 0.5, 0.999999]) {
      let now = 0;
      const budget = new rc.RetryBudget(() => now);
      let delay = budget.next(() => r);
      let n = 0;
      while (delay !== null && n < 100) {
        n++;
        const at = now + delay;
        if (at > latest) {
          latest = at;
          latestCase = `attempts failing after ${attemptMs} ms, jitter ${r}`;
        }
        now = at + attemptMs;
        delay = budget.next(() => r);
      }
      if (delay !== null || now > rc.RECONNECT_GIVE_UP_MS + attemptMs) allGaveUp = false;
    }
  }
  check(latest <= rc.RECONNECT_GIVE_UP_MS, `no attempt is scheduled after the two minutes (latest at ${latest} ms, ${latestCase})`);
  check(allGaveUp, "the give-up comes when the last attempt (due by the two-minute mark) has failed");
  let now = 0;
  const budget = new rc.RetryBudget(() => now);
  budget.next(() => 0.5);
  now = 119000;
  const lastDelay = budget.next(() => 0.5);
  check(lastDelay !== null && lastDelay <= 1000, `a failure at 119 s waits at most the second that is left (${lastDelay} ms)`);
}
{
  // RC-1: waitWithin limits the wait for a viewer-session create, never the request: a session the API answers after
  // the wait ended (timeout, or the attempt was given up) still reaches `late`, which deletes it
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const settle = (p) =>
    p.then(
      (value) => ({ value }),
      (error) => ({ error }),
    );
  /** An API whose create stores the session at once and answers after `answerMs`. */
  function slowApi(answerMs, fail = false) {
    const open = new Set();
    let n = 0;
    const create = () => {
      const id = `vs${++n}`;
      open.add(id);
      return sleep(answerMs).then(() => {
        if (fail) throw new Error("502");
        return { viewer_session_id: id };
      });
    };
    return { open, create, deleteSession: (id) => open.delete(id) };
  }
  const late = (api, calls) => (s) => {
    calls.push(s.viewer_session_id);
    api.deleteSession(s.viewer_session_id);
  };
  {
    const api = slowApi(10);
    const calls = [];
    const out = await settle(rc.waitWithin(api.create(), 200, new AbortController().signal, late(api, calls)));
    check(out.value?.viewer_session_id === "vs1" && calls.length === 0, "an answer in time is the attempt's session (not deleted)");
  }
  {
    const api = slowApi(120);
    const calls = [];
    const started = Date.now();
    const out = await settle(rc.waitWithin(api.create(), 40, new AbortController().signal, late(api, calls)));
    const waited = Date.now() - started;
    check(out.error?.name === "TimeoutError" && waited < 110, `a slow create ends the wait at the timeout (${out.error?.name}, ${waited} ms)`);
    check(api.open.size === 1 && calls.length === 0, "the session the API already stored is still open when the wait ends");
    await sleep(150);
    check(calls.join() === "vs1" && api.open.size === 0, `its late answer is deleted, nothing stays open (${api.open.size} open)`);
  }
  {
    const api = slowApi(80);
    const calls = [];
    const ctrl = new AbortController();
    const pending = settle(rc.waitWithin(api.create(), 5000, ctrl.signal, late(api, calls)));
    await sleep(10);
    ctrl.abort(); // the player was unmounted, or the attempt released, while the create was on its way
    const out = await pending;
    check(out.error?.name === "AbortError", `an abort ends the wait at once (${out.error?.name})`);
    await sleep(120);
    check(calls.join() === "vs1" && api.open.size === 0, "a create answering after the abort is deleted too");
  }
  {
    const api = slowApi(60);
    const calls = [];
    const ctrl = new AbortController();
    ctrl.abort();
    const out = await settle(rc.waitWithin(api.create(), 5000, ctrl.signal, late(api, calls)));
    await sleep(100);
    check(out.error?.name === "AbortError" && calls.join() === "vs1" && api.open.size === 0, "an already aborted wait deletes the late session");
  }
  {
    const failing = slowApi(60, true);
    const calls = [];
    const out = await settle(rc.waitWithin(failing.create(), 20, new AbortController().signal, late(failing, calls)));
    await sleep(100);
    check(out.error?.name === "TimeoutError" && calls.length === 0, "a create failing after the timeout calls nothing (no unhandled rejection)");
    const inTime = slowApi(5, true);
    const out2 = await settle(rc.waitWithin(inTime.create(), 500, new AbortController().signal, late(inTime, calls)));
    check(out2.error?.message === "502" && calls.length === 0, "a create failing in time passes its error on");
  }
  {
    // the reviewer's scenario: every retry against an API answering after 20 s (wait 15 s): no session stays open
    const api = slowApi(100);
    const calls = [];
    for (let i = 0; i < 6; i++) await settle(rc.waitWithin(api.create(), 75, new AbortController().signal, late(api, calls)));
    await sleep(150);
    check(calls.length === 6 && api.open.size === 0, `six timed-out creates: six late sessions deleted, ${api.open.size} open`);
  }
}
{
  const create = (status, code = "x") => rc.onCreateFailure(status, code);
  check(create(401, "unauthenticated") === "signed_out", "create 401: signed out, no retry (the login redirect)");
  check(create(403, "forbidden") === "unavailable" && create(404, "not_found") === "unavailable", "create 403/404: unavailable, no loop");
  check(create(409, "forwarding_off") === "forwarding_off", "create 409 forwarding_off: forwarding is off, no retry");
  const transient = [create(0, "network_error"), create(0, "timeout"), create(429, "rate_limited"), create(502, "service_unavailable"), create(500, "internal")];
  check(transient.every((o) => o === "retry"), `create network error, timeout, 429, 5xx: retry (${transient.join()})`);
  check(rc.onRenewFailure(404) === "reconnect" && rc.onRenewFailure(409) === "reconnect", "renew 404/409 (session ended): a new viewer session");
  check(rc.onRenewFailure(403) === "reconnect", "renew 403 (access changed): a new viewer session decides");
  check(rc.onRenewFailure(401) === "signed_out", "renew 401: signed out, no retry");
  const later = [0, 429, 500, 502, 503].map((s) => rc.onRenewFailure(s));
  check(later.every((o) => o === "renew_later"), `renew network error, 429, 5xx: renew again later (${later.join()})`);
}
{
  check(!rc.retriesPaused(null, 1e9), "a visible tab never pauses retries");
  check(!rc.retriesPaused(1000, 1000 + rc.HIDDEN_PAUSE_MS - 1), "a tab hidden briefly keeps retrying");
  check(rc.retriesPaused(1000, 1000 + rc.HIDDEN_PAUSE_MS), "a tab hidden for long pauses retries");
  check(rc.DISCONNECTED_GRACE_MS >= 2000 && rc.DISCONNECTED_GRACE_MS <= 5000, `"disconnected" gets a short grace (${rc.DISCONNECTED_GRACE_MS} ms)`);
}
{
  const stats = new Map([
    ["a", { type: "inbound-rtp", kind: "video", bytesReceived: 1000 }],
    ["b", { type: "inbound-rtp", kind: "audio", bytesReceived: 50000 }],
    ["c", { type: "inbound-rtp", mediaType: "video", bytesReceived: 24 }],
    ["d", { type: "outbound-rtp", kind: "video", bytesSent: 7 }],
    ["e", { type: "transport", bytesReceived: 99999 }],
    ["f", { type: "inbound-rtp", kind: "video", bytesReceived: "12" }],
  ]);
  check(rc.inboundVideoBytes(stats) === 1024, `inboundVideoBytes counts received video only (${rc.inboundVideoBytes(stats)})`);
  check(rc.inboundVideoBytes(new Map()) === null, "no video stats: unknown, not zero");
  check(rc.inboundVideoBytes(new Map([["x", null], ["y", 5]])) === null, "malformed stats entries are skipped");

  const w = new rc.StallWatch(0);
  let flowing = true;
  for (let t = 1000, b = 100; t <= 60000; t += 1000, b += 500) if (w.stalled(b, t)) flowing = false;
  check(flowing, "video bytes growing every second: never a stall");
  const s = new rc.StallWatch(0);
  s.stalled(5000, 1000);
  check(!s.stalled(5000, 1000 + rc.STALL_MS - 1), "unchanged bytes for less than STALL_MS: still playing");
  check(s.stalled(5000, 1000 + rc.STALL_MS), "unchanged bytes for STALL_MS: the session ended");
  const u = new rc.StallWatch(0);
  u.stalled(5000, 1000);
  check(!u.stalled(null, 1000 + rc.STALL_MS * 3), "an unknown reading is never a stall");
  check(!u.stalled(5000, 1000 + rc.STALL_MS * 3 + 1000), "and restarts the wait");
}

console.log(failed ? `FAILED ${failed}` : "ALL OK");
process.exit(failed ? 1 : 0);
