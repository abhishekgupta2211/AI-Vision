// Unit checks of the web app's security-relevant pure helpers, run by test_web_units.py with the installed Node
// (TypeScript type stripping, no build, no extra packages):
//   node lib_checks.mjs <frontend/apps/web/lib>
// lib/api.ts safeNext (the login next= target), lib/whep.ts whepResourceUrl (where the view ticket may be sent) and
// lib/clock.ts (server time from the Date header). Prints one line per check and exits 1 when any check fails.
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

console.log(failed ? `FAILED ${failed}` : "ALL OK");
process.exit(failed ? 1 : 0);
