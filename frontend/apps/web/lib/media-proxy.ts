// Same-origin proxy to the media server's WHEP endpoints, used by the route handlers under app/media (server only).
//
// The API hands out whep_url values /media/<path>/whep on this origin. Only what a WHEP player needs goes through:
// POST of the SDP offer to /<path>/whep and PATCH/DELETE of the session resource /<path>/whep/<id>, carrying only the
// Authorization (view ticket), Content-Type and If-Match headers. Cookies and every other browser header stay here, so
// the session cookie never reaches the media server; MediaMTX's own HTML player pages and its other endpoints are not
// reachable through this origin; and every answer carries nosniff, no framing, no referrer and no-store. (A Next
// rewrite would proxy everything under the prefix and drop the configured response headers.) In production Caddy
// routes /media the same way.
//
// AIV_MEDIA_ORIGIN (default http://127.0.0.1:8889) is read by the running server (next dev / next start).

const DEFAULT_MEDIA_ORIGIN = "http://127.0.0.1:8889";
// MediaMTX path names here are keyed hashes (letters and digits); its WHEP session ids are UUIDs
const MEDIA_PATH = /^[A-Za-z0-9_-]{1,128}$/;
const WHEP_SESSION = /^[0-9A-Fa-f-]{1,64}$/;
const MAX_BODY_BYTES = 64 * 1024; // an SDP offer is a few kilobytes
const UPSTREAM_TIMEOUT_MS = 15000;
const REQUEST_HEADERS = ["authorization", "content-type", "if-match"];
const RESPONSE_HEADERS = ["content-type", "location", "etag", "accept-patch", "link"];
const SECURITY_HEADERS: Record<string, string> = {
  "X-Content-Type-Options": "nosniff",
  "X-Frame-Options": "DENY",
  "Referrer-Policy": "no-referrer",
  "Cache-Control": "no-store",
};

let mediaOriginValue: string | null = null;

function mediaOrigin(): string {
  if (mediaOriginValue) return mediaOriginValue;
  const value = (process.env.AIV_MEDIA_ORIGIN || DEFAULT_MEDIA_ORIGIN).replace(/\/+$/, "");
  if (!/^https?:\/\/[^/@\s]+$/.test(value)) {
    throw new Error(`AIV_MEDIA_ORIGIN must be an origin such as ${DEFAULT_MEDIA_ORIGIN} (no path, no credentials)`);
  }
  mediaOriginValue = value;
  return value;
}

function reply(status: number, body: ArrayBuffer | string | null, headers: Record<string, string> = {}): Response {
  return new Response(body, { status, headers: { ...headers, ...SECURITY_HEADERS } });
}

function problem(status: number, code: string, title: string): Response {
  return reply(status, JSON.stringify({ type: "about:blank", title, status, code }), {
    "Content-Type": "application/problem+json",
  });
}

/** The answer to OPTIONS: the methods of the endpoint, without asking the media server. */
export function whepOptions(methods: string): Response {
  return reply(204, null, { Allow: methods });
}

/**
 * Forwards one WHEP request to the media server: the offer (`session` undefined) or the session resource. Invalid
 * path or session ids answer 404 without contacting the media server.
 */
export async function forwardWhep(request: Request, path: string, session?: string): Promise<Response> {
  if (!MEDIA_PATH.test(path) || (session !== undefined && !WHEP_SESSION.test(session))) {
    return problem(404, "not_found", "Not found.");
  }
  let body: ArrayBuffer | undefined;
  if (request.method === "POST" || request.method === "PATCH") {
    if (Number(request.headers.get("content-length") ?? "0") > MAX_BODY_BYTES) {
      return problem(413, "payload_too_large", "The request body is too large.");
    }
    body = await request.arrayBuffer();
    if (body.byteLength > MAX_BODY_BYTES) return problem(413, "payload_too_large", "The request body is too large.");
  }
  const headers = new Headers();
  for (const name of REQUEST_HEADERS) {
    const value = request.headers.get(name);
    if (value !== null) headers.set(name, value);
  }

  const resource = `/${path}/whep${session === undefined ? "" : `/${session}`}`;
  let upstream: Response;
  try {
    upstream = await fetch(mediaOrigin() + resource, {
      method: request.method,
      headers,
      body,
      redirect: "manual",
      cache: "no-store",
      signal: AbortSignal.any([request.signal, AbortSignal.timeout(UPSTREAM_TIMEOUT_MS)]),
    });
  } catch {
    return problem(502, "media_unreachable", "The live video server could not be reached.");
  }

  const out: Record<string, string> = {};
  for (const name of RESPONSE_HEADERS) {
    const value = upstream.headers.get(name);
    if (value !== null) out[name] = value;
  }
  // MediaMTX names the session resource relative to its own root (/<path>/whep/<id>); on this origin it is under /media
  const location = out.location;
  if (location?.startsWith(`/${path}/whep/`)) out.location = `/media${location}`;
  const payload = upstream.status === 204 || upstream.status === 304 ? null : await upstream.arrayBuffer();
  return reply(upstream.status, payload, out);
}
