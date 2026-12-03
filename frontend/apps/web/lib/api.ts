// Typed client for the tenant API. Every call is same-origin (/api/v1 is proxied by Next), sends the session cookie,
// adds X-AIV-Request: 1 on unsafe methods (the backend's CSRF check) and turns RFC 9457 problem responses into ApiError.
// Clients branch on ApiError.code, never on the text.

import { noteServerDate } from "./clock";
import type {
  AcceptInvitationInput,
  AcceptInvitationResult,
  AiConfig,
  AiConfigInput,
  AiEvent,
  Camera,
  CameraListItem,
  CameraPatch,
  Company,
  Edge,
  EventStatus,
  EventTransition,
  Invitation,
  InvitationInput,
  InvitationLookup,
  Items,
  Member,
  MemberPatch,
  NotificationList,
  Pairing,
  PairingCode,
  Recorder,
  RecorderDetail,
  Region,
  Session,
  Site,
  SiteInput,
  SiteListItem,
  ViewerSession,
} from "./types";

const BASE = "/api/v1";
const UNSAFE = new Set(["POST", "PUT", "PATCH", "DELETE"]);
const SIGNED_OUT_CODES = new Set(["unauthenticated", "session_expired"]);

export interface FieldError {
  field: string;
  message: string;
}

interface ApiErrorInit {
  status: number;
  code: string;
  title: string;
  detail?: string;
  fieldErrors?: FieldError[];
  requestId?: string | null;
  body?: Record<string, unknown>;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly title: string;
  readonly detail?: string;
  readonly fieldErrors: FieldError[];
  readonly requestId: string | null;
  readonly body: Record<string, unknown>;

  constructor(init: ApiErrorInit) {
    super(init.detail || init.title);
    this.name = "ApiError";
    this.status = init.status;
    this.code = init.code;
    this.title = init.title;
    this.detail = init.detail;
    this.fieldErrors = init.fieldErrors ?? [];
    this.requestId = init.requestId ?? null;
    this.body = init.body ?? {};
  }

  /** The text to show a person: the problem detail when present, otherwise its title. */
  get userMessage(): string {
    return this.detail || this.title;
  }

  fieldError(field: string): string | undefined {
    return this.fieldErrors.find((e) => e.field === field)?.message;
  }
}

/** Without a code: narrows to ApiError. With a code: true only for an ApiError with that code (no narrowing, so the
 * false branch keeps its type). */
export function isApiError(err: unknown): err is ApiError;
export function isApiError(err: unknown, code: string): boolean;
export function isApiError(err: unknown, code?: string): boolean {
  return err instanceof ApiError && (code === undefined || err.code === code);
}

/** Any thrown value as an ApiError, so pages render one error shape. */
export function toApiError(err: unknown): ApiError {
  if (err instanceof ApiError) return err;
  return new ApiError({
    status: 0,
    code: "client_error",
    title: err instanceof Error && err.message ? err.message : "Something went wrong. Try again.",
  });
}

function problemFrom(res: Response, data: unknown): ApiError {
  const requestId = res.headers.get("x-request-id");
  if (data && typeof data === "object" && typeof (data as { code?: unknown }).code === "string") {
    const body = data as Record<string, unknown>;
    const errors = Array.isArray(body.errors) ? (body.errors as FieldError[]) : [];
    return new ApiError({
      status: res.status,
      code: body.code as string,
      title: typeof body.title === "string" ? body.title : `Request failed (HTTP ${res.status}).`,
      detail: typeof body.detail === "string" ? body.detail : undefined,
      fieldErrors: errors.filter((e) => e && typeof e.field === "string" && typeof e.message === "string"),
      requestId,
      body,
    });
  }
  const unavailable = res.status === 502 || res.status === 503 || res.status === 504 || res.status === 500;
  return new ApiError({
    status: res.status,
    code: unavailable ? "service_unavailable" : `http_${res.status}`,
    title: unavailable
      ? "The service is not reachable right now. Try again in a moment."
      : `The server answered with an unexpected response (HTTP ${res.status}).`,
    requestId,
  });
}

const SAME_ORIGIN_BASE = "http://same-origin.invalid";

/** Backslashes (browsers read them as "/"), ASCII controls (the URL parser drops tab and newline) and white space never
 * occur in this app's paths; refusing them up front keeps the checks in safeNext simple. */
function hasUnsafePathChars(value: string): boolean {
  for (let i = 0; i < value.length; i++) {
    const c = value.charCodeAt(i);
    if (c <= 0x20 || c === 0x5c || c === 0x7f) return true;
  }
  return /\s/.test(value);
}

/**
 * A same-origin path to return to after signing in; anything else falls back to the dashboard.
 *
 * The result, not the input, is what gets checked: the URL parser resolves dot segments, so an input such as
 * "/..//evil.example/x" or "/%2e%2e//evil.example/x" normalises to "//evil.example/x", which a browser or router
 * reads as another host. The returned value must start with exactly one "/" and parse back to the same path on this
 * origin.
 */
export function safeNext(next: string | null | undefined, fallback = "/dashboard"): string {
  if (!next?.startsWith("/") || next.startsWith("//") || hasUnsafePathChars(next)) return fallback;
  try {
    const url = new URL(next, SAME_ORIGIN_BASE);
    if (url.origin !== SAME_ORIGIN_BASE) return fallback;
    const path = url.pathname;
    if (!path.startsWith("/") || path.startsWith("//") || hasUnsafePathChars(path)) return fallback;
    if (path === "/login" || path.startsWith("/login/") || path.startsWith("/register")) return fallback;
    const out = path + url.search + url.hash;
    if (out.startsWith("//") || hasUnsafePathChars(out)) return fallback;
    // idempotent: reading the result again lands on the same path of this origin
    const again = new URL(out, SAME_ORIGIN_BASE);
    if (again.origin !== SAME_ORIGIN_BASE || again.pathname !== path) return fallback;
    return out;
  } catch {
    return fallback;
  }
}

export function loginHref(next?: string): string {
  const target = next ? safeNext(next, "") : "";
  return target ? `/login?next=${encodeURIComponent(target)}` : "/login";
}

function redirectToLogin(): void {
  if (typeof window === "undefined") return;
  const { pathname, search } = window.location;
  if (pathname === "/login" || pathname.startsWith("/register")) return;
  // A full navigation drops every in-memory cache and media session of the signed-out user.
  window.location.assign(loginHref(pathname + search));
}

function isTimeout(value: unknown): boolean {
  return value instanceof DOMException && value.name === "TimeoutError";
}

/** What a failed fetch (or body read) becomes: the caller's own abort stays an AbortError, a timeout from
 * timeoutSignal becomes ApiError "timeout", anything else ApiError "network_error". */
function requestFailure(err: unknown, signal: AbortSignal | undefined): unknown {
  if (isTimeout(err) || (signal?.aborted && isTimeout(signal.reason))) {
    return new ApiError({
      status: 0,
      code: "timeout",
      title: "The server took too long to answer. Try again in a moment.",
    });
  }
  if (err instanceof DOMException && err.name === "AbortError") return err;
  return new ApiError({
    status: 0,
    code: "network_error",
    title: "The server could not be reached. Check your connection and try again.",
  });
}

/**
 * A signal for one request: it aborts with a TimeoutError after `ms`, or as soon as `parent` aborts. Call dispose()
 * when the request has settled, so the timer and the listener on `parent` go away. Background polls use it, so a
 * hanging request ends (and shows as an error) instead of holding the poller.
 */
export function timeoutSignal(
  parent: AbortSignal | undefined,
  ms: number,
): { signal: AbortSignal; dispose: () => void } {
  const ctrl = new AbortController();
  const onAbort = () => ctrl.abort(parent?.reason);
  const timer = setTimeout(() => ctrl.abort(new DOMException("The request took too long.", "TimeoutError")), ms);
  if (parent?.aborted) onAbort();
  else parent?.addEventListener("abort", onAbort, { once: true });
  return {
    signal: ctrl.signal,
    dispose: () => {
      clearTimeout(timer);
      parent?.removeEventListener("abort", onAbort);
    },
  };
}

type Method = "GET" | "POST" | "PUT" | "PATCH" | "DELETE";

export interface RequestOptions {
  method?: Method;
  body?: unknown;
  signal?: AbortSignal;
  /** Redirect to /login on 401 unauthenticated or session_expired (default true). */
  authRedirect?: boolean;
  keepalive?: boolean;
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const method = options.method ?? "GET";
  const headers: Record<string, string> = { Accept: "application/json, application/problem+json" };
  if (UNSAFE.has(method)) headers["X-AIV-Request"] = "1";
  let body: string | undefined;
  if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(options.body);
  }
  let res: Response;
  let text = "";
  try {
    res = await fetch(BASE + path, {
      method,
      headers,
      body,
      credentials: "same-origin",
      cache: "no-store",
      signal: options.signal,
      keepalive: options.keepalive,
    });
    noteServerDate(res.headers.get("date"));
    // the body is read under the same signal: a timeout or an abort can also land here
    if (res.status !== 204) text = await res.text();
  } catch (err) {
    throw requestFailure(err, options.signal);
  }
  if (res.status === 204) return undefined as T;
  let data: unknown = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = null;
    }
  }
  if (!res.ok) {
    const err = problemFrom(res, data);
    if (res.status === 401 && SIGNED_OUT_CODES.has(err.code) && options.authRedirect !== false) redirectToLogin();
    throw err;
  }
  return data as T;
}

const id = (value: string) => encodeURIComponent(value);

/** "?a=1&b=2" from the defined, non-empty values (URL-encoded), or "" when there are none. */
function query(params: Record<string, string | number | undefined>): string {
  const qs = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== "") qs.set(key, String(value));
  }
  const text = qs.toString();
  return text ? `?${text}` : "";
}

export interface EventQuery {
  status?: EventStatus;
  cameraId?: string;
  /** occurred_at of the last event already shown: the page holds only older events. */
  before?: string;
  /** id of that last event: with `before`, an exact cursor (events with the same occurred_at are not skipped). */
  beforeId?: string;
  /** 1..200 (the API's default is 50). */
  limit?: number;
}

/** Same-origin URL of an event's snapshot (image/png, needs evidence.read), for an <img> element. */
export function eventSnapshotUrl(eventId: string): string {
  return `${BASE}/events/${id(eventId)}/snapshot`;
}

export interface RegisterInput {
  email: string;
  company_name: string;
  country: string;
  home_region: string;
}

export interface RegisterCompleteInput {
  token: string;
  password: string;
  display_name: string;
}

export const api = {
  regions: (signal?: AbortSignal) => apiRequest<Items<Region>>("/regions", { signal, authRedirect: false }),
  register: (input: RegisterInput) =>
    apiRequest<{ status: string; message: string }>("/auth/register", {
      method: "POST",
      body: input,
      authRedirect: false,
    }),
  registerComplete: (input: RegisterCompleteInput) =>
    apiRequest<{ tenant_id: string; user_id: string }>("/auth/register/complete", {
      method: "POST",
      body: input,
      authRedirect: false,
    }),
  login: (email: string, password: string) =>
    apiRequest<{ status: string }>("/auth/login", { method: "POST", body: { email, password }, authRedirect: false }),
  logout: () => apiRequest<void>("/auth/logout", { method: "POST", authRedirect: false }),
  session: (options: { signal?: AbortSignal; authRedirect?: boolean } = {}) =>
    apiRequest<Session>("/auth/session", options),
  reauth: (password: string) =>
    apiRequest<{ reauth_at: string }>("/auth/reauth", { method: "POST", body: { password }, authRedirect: true }),

  lookupInvitation: (token: string, signal?: AbortSignal) =>
    apiRequest<InvitationLookup>("/auth/invitations/lookup", {
      method: "POST",
      body: { token },
      authRedirect: false,
      signal,
    }),
  acceptInvitation: (input: AcceptInvitationInput) =>
    apiRequest<AcceptInvitationResult>("/auth/invitations/accept", {
      method: "POST",
      body: input,
      authRedirect: false,
    }),

  company: (signal?: AbortSignal) => apiRequest<Company>("/company", { signal }),

  listSites: (signal?: AbortSignal) => apiRequest<Items<SiteListItem>>("/sites", { signal }),
  getSite: (siteId: string, signal?: AbortSignal) => apiRequest<Site>(`/sites/${id(siteId)}`, { signal }),
  createSite: (input: SiteInput) => apiRequest<Site>("/sites", { method: "POST", body: input }),
  updateSite: (siteId: string, input: Partial<SiteInput>) =>
    apiRequest<Site>(`/sites/${id(siteId)}`, { method: "PATCH", body: input }),
  deleteSite: (siteId: string) => apiRequest<void>(`/sites/${id(siteId)}`, { method: "DELETE" }),

  createPairingCode: (siteId: string) =>
    apiRequest<PairingCode>(`/sites/${id(siteId)}/edge-pairing-codes`, { method: "POST" }),
  listPairings: (signal?: AbortSignal) => apiRequest<Items<Pairing>>("/edge-pairings", { signal }),
  confirmPairing: (pairingId: string, matchCode: string, name?: string) =>
    apiRequest<Edge>(`/edge-pairings/${id(pairingId)}/confirm`, {
      method: "POST",
      body: name ? { match_code: matchCode, name } : { match_code: matchCode },
    }),
  cancelPairing: (pairingId: string) => apiRequest<void>(`/edge-pairings/${id(pairingId)}/cancel`, { method: "POST" }),

  listEdges: (signal?: AbortSignal) => apiRequest<Items<Edge>>("/edges", { signal }),
  getEdge: (edgeId: string, signal?: AbortSignal) => apiRequest<Edge>(`/edges/${id(edgeId)}`, { signal }),
  renameEdge: (edgeId: string, name: string) =>
    apiRequest<Edge>(`/edges/${id(edgeId)}`, { method: "PATCH", body: { name } }),
  revokeEdge: (edgeId: string) => apiRequest<Edge>(`/edges/${id(edgeId)}/revoke`, { method: "POST" }),

  listRecorders: (signal?: AbortSignal) => apiRequest<Items<Recorder>>("/recorders", { signal }),
  getRecorder: (recorderId: string, signal?: AbortSignal) =>
    apiRequest<RecorderDetail>(`/recorders/${id(recorderId)}`, { signal }),

  listCameras: (signal?: AbortSignal) => apiRequest<Items<CameraListItem>>("/cameras", { signal }),
  getCamera: (cameraId: string, signal?: AbortSignal) => apiRequest<Camera>(`/cameras/${id(cameraId)}`, { signal }),
  updateCamera: (cameraId: string, patch: CameraPatch) =>
    apiRequest<Camera>(`/cameras/${id(cameraId)}`, { method: "PATCH", body: patch }),

  createViewerSession: (cameraId: string, signal?: AbortSignal) =>
    apiRequest<ViewerSession>(`/cameras/${id(cameraId)}/viewer-sessions`, { method: "POST", signal }),
  renewViewerSession: (viewerSessionId: string) =>
    apiRequest<ViewerSession>(`/viewer-sessions/${id(viewerSessionId)}/renew`, { method: "POST" }),
  deleteViewerSession: (viewerSessionId: string) =>
    apiRequest<void>(`/viewer-sessions/${id(viewerSessionId)}`, {
      method: "DELETE",
      keepalive: true,
      authRedirect: false,
    }),

  getAiConfig: (cameraId: string, signal?: AbortSignal) =>
    apiRequest<AiConfig>(`/cameras/${id(cameraId)}/ai`, { signal }),
  putAiConfig: (cameraId: string, input: AiConfigInput) =>
    apiRequest<AiConfig>(`/cameras/${id(cameraId)}/ai`, { method: "PUT", body: input }),

  listEvents: (q: EventQuery = {}, signal?: AbortSignal) =>
    apiRequest<Items<AiEvent>>(
      `/events${query({
        status: q.status,
        camera_id: q.cameraId,
        before: q.before,
        before_id: q.before ? q.beforeId : undefined,
        limit: q.limit,
      })}`,
      { signal },
    ),
  getEvent: (eventId: string, signal?: AbortSignal) => apiRequest<AiEvent>(`/events/${id(eventId)}`, { signal }),
  acknowledgeEvent: (eventId: string) =>
    apiRequest<EventTransition>(`/events/${id(eventId)}/acknowledge`, { method: "POST" }),
  resolveEvent: (eventId: string) => apiRequest<EventTransition>(`/events/${id(eventId)}/resolve`, { method: "POST" }),

  listNotifications: (limit: number, signal?: AbortSignal) =>
    apiRequest<NotificationList>(`/notifications${query({ limit })}`, { signal }),
  markNotificationsRead: (target: { ids: string[] } | { all: true }) =>
    apiRequest<{ marked: number }>("/notifications/read", { method: "POST", body: target }),

  listUsers: (signal?: AbortSignal) => apiRequest<Items<Member>>("/users", { signal }),
  getUser: (membershipId: string, signal?: AbortSignal) => apiRequest<Member>(`/users/${id(membershipId)}`, { signal }),
  updateUser: (membershipId: string, patch: MemberPatch) =>
    apiRequest<Member>(`/users/${id(membershipId)}`, { method: "PATCH", body: patch }),
  removeUser: (membershipId: string) => apiRequest<void>(`/users/${id(membershipId)}`, { method: "DELETE" }),

  listInvitations: (signal?: AbortSignal) => apiRequest<Items<Invitation>>("/invitations", { signal }),
  createInvitation: (input: InvitationInput) => apiRequest<Invitation>("/invitations", { method: "POST", body: input }),
  revokeInvitation: (invitationId: string) =>
    apiRequest<void>(`/invitations/${id(invitationId)}`, { method: "DELETE" }),
  resendInvitation: (invitationId: string) =>
    apiRequest<Invitation>(`/invitations/${id(invitationId)}/resend`, { method: "POST" }),
};
