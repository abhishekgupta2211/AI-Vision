// Typed client for the Super Admin (platform) API. It mirrors lib/api.ts but is a SEPARATE client for a SEPARATE
// service: every call is same-origin (/admin-api is proxied by Next to the admin API's /admin/v1), sends the
// __Host-aiv_adm cookie, adds X-AIV-Admin: 1 on unsafe methods (the admin CSRF check) and turns RFC 9457 problem
// responses into AdminApiError. On 401 unauthenticated it sends the browser to /admin/login — never the customer
// /login. The admin console shows only platform-level data (counts and the D-035 tenant column allowlist); it never
// reaches tenant video, cameras, events or snapshots.

import { ApiError, type FieldError } from "./api";
import { noteServerDate } from "./clock";

const BASE = "/admin-api";
const UNSAFE = new Set(["POST", "PUT", "PATCH", "DELETE"]);

interface AdminApiErrorInit {
  status: number;
  code: string;
  title: string;
  detail?: string;
  fieldErrors?: FieldError[];
  requestId?: string | null;
  body?: Record<string, unknown>;
}

/**
 * The admin client's error. It extends the shared ApiError (lib/api.ts) so useApiData and the UI primitives (FormError,
 * ErrorState, …) treat it like any other API error — its code, status and request id survive the shared toApiError —
 * while staying a distinct type for isAdminApiError. The admin client is otherwise fully separate from the tenant client.
 */
export class AdminApiError extends ApiError {
  constructor(init: AdminApiErrorInit) {
    super(init);
    this.name = "AdminApiError";
  }
}

export function isAdminApiError(err: unknown): err is AdminApiError;
export function isAdminApiError(err: unknown, code: string): boolean;
export function isAdminApiError(err: unknown, code?: string): boolean {
  return err instanceof AdminApiError && (code === undefined || err.code === code);
}

/** Any thrown value as an AdminApiError, so pages render one error shape. */
export function toAdminApiError(err: unknown): AdminApiError {
  if (err instanceof AdminApiError) return err;
  return new AdminApiError({
    status: 0,
    code: "client_error",
    title: err instanceof Error && err.message ? err.message : "Something went wrong. Try again.",
  });
}

function problemFrom(res: Response, data: unknown): AdminApiError {
  const requestId = res.headers.get("x-request-id");
  if (data && typeof data === "object" && typeof (data as { code?: unknown }).code === "string") {
    const body = data as Record<string, unknown>;
    const errors = Array.isArray(body.errors) ? (body.errors as FieldError[]) : [];
    return new AdminApiError({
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
  return new AdminApiError({
    status: res.status,
    code: unavailable ? "service_unavailable" : `http_${res.status}`,
    title: unavailable
      ? "The admin service is not reachable right now. Try again in a moment."
      : `The server answered with an unexpected response (HTTP ${res.status}).`,
    requestId,
  });
}

/** A signed-out admin goes to the platform sign-in, never the customer /login. */
function redirectToAdminLogin(): void {
  if (typeof window === "undefined") return;
  if (window.location.pathname === "/admin/login") return;
  // A full navigation drops every in-memory view of the signed-out operator.
  window.location.assign("/admin/login");
}

function requestFailure(err: unknown): unknown {
  if (err instanceof DOMException && err.name === "AbortError") return err;
  return new AdminApiError({
    status: 0,
    code: "network_error",
    title: "The admin service could not be reached. Check your connection and try again.",
  });
}

type Method = "GET" | "POST" | "PUT" | "PATCH" | "DELETE";

export interface AdminRequestOptions {
  method?: Method;
  body?: unknown;
  signal?: AbortSignal;
  /** Redirect to /admin/login on 401 unauthenticated (default true). */
  authRedirect?: boolean;
}

export async function adminRequest<T>(path: string, options: AdminRequestOptions = {}): Promise<T> {
  const method = options.method ?? "GET";
  const headers: Record<string, string> = { Accept: "application/json, application/problem+json" };
  if (UNSAFE.has(method)) headers["X-AIV-Admin"] = "1";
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
    });
    noteServerDate(res.headers.get("date"));
    if (res.status !== 204) text = await res.text();
  } catch (err) {
    throw requestFailure(err);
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
    if (res.status === 401 && err.code === "unauthenticated" && options.authRedirect !== false) redirectToAdminLogin();
    throw err;
  }
  return data as T;
}

const id = (value: string) => encodeURIComponent(value);

// --------------------------------------------------------------------------------------------- shapes

export type AdminStage = "enroll" | "full";
export type TenantStatus = "active" | "suspended" | "closing" | "closed";
export type ServiceProfile = "full" | "read_only" | "blocked";
export type SuspendMode = "read_only" | "blocked";

export interface AdminUser {
  id: string;
  email: string;
  display_name: string;
}

export interface AdminSession {
  admin_user: AdminUser;
  stage: AdminStage;
  totp_enabled: boolean;
  reauth_at: string | null;
}

export interface ActivateResult {
  admin_user_id: string;
  session_id: string;
  stage: "enroll";
}

export interface LoginResult {
  session_id: string;
  stage: AdminStage;
}

export interface TotpEnrollResult {
  secret_base32: string;
  otpauth_uri: string;
}

export interface TenantCounts {
  sites: number;
  cameras: number;
  edges: number;
  users: number;
}

export interface AdminOverview {
  tenants: { total: number; active: number; suspended: number; closing_closed: number };
  sites: number;
  cameras: number;
  edges: { total: number; online: number };
  users: number;
  events_24h: number;
  snapshots: number;
}

export interface TenantListItem {
  id: string;
  ref: string;
  name: string;
  country: string;
  home_region: string;
  status: TenantStatus;
  service_profile: ServiceProfile;
  created_at: string;
  counts: TenantCounts;
}

export interface TenantDetail extends TenantListItem {
  event_count_24h: number;
}

export interface TenantStatusResult {
  status: TenantStatus;
  service_profile: ServiceProfile;
}

export interface ActivateInput {
  token: string;
  password: string;
  display_name: string;
}

export interface LoginInput {
  email: string;
  password: string;
  totp_code?: string;
}

export const adminApi = {
  activate: (input: ActivateInput) =>
    adminRequest<ActivateResult>("/auth/activate", { method: "POST", body: input, authRedirect: false }),
  login: (input: LoginInput) =>
    adminRequest<LoginResult>("/auth/login", { method: "POST", body: input, authRedirect: false }),
  session: (options: { signal?: AbortSignal; authRedirect?: boolean } = {}) =>
    adminRequest<AdminSession>("/auth/session", options),
  totpEnroll: () => adminRequest<TotpEnrollResult>("/auth/totp/enroll", { method: "POST" }),
  totpConfirm: (code: string) =>
    adminRequest<{ stage: "full" }>("/auth/totp/confirm", { method: "POST", body: { code } }),
  reauth: (password: string) =>
    adminRequest<{ reauth_at: string }>("/auth/reauth", { method: "POST", body: { password } }),
  logout: () => adminRequest<void>("/auth/logout", { method: "POST", authRedirect: false }),

  overview: (signal?: AbortSignal) => adminRequest<AdminOverview>("/overview", { signal }),
  listTenants: (signal?: AbortSignal) => adminRequest<{ items: TenantListItem[] }>("/tenants", { signal }),
  getTenant: (tenantId: string, signal?: AbortSignal) =>
    adminRequest<TenantDetail>(`/tenants/${id(tenantId)}`, { signal }),
  suspendTenant: (tenantId: string, input: { reason: string; mode: SuspendMode }) =>
    adminRequest<TenantStatusResult>(`/tenants/${id(tenantId)}/suspend`, { method: "POST", body: input }),
  activateTenant: (tenantId: string, input: { reason?: string } = {}) =>
    adminRequest<TenantStatusResult>(`/tenants/${id(tenantId)}/activate`, { method: "POST", body: input }),
};
