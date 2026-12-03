// Technobren AI Vision customer web app (Next 16, App Router).
//
// The browser talks only to this origin: /api/* is proxied to the tenant API, so the __Host-aiv_sid session cookie and
// the X-AIV-Request CSRF header stay same-origin (D-090). AIV_API_ORIGIN is read when the config loads (next dev, next
// build); rewrites are recorded in the build output, so set it before `next build` for `next start`. The media
// server's WHEP endpoints are served under /media by route handlers (app/media, lib/media-proxy.ts), not by a rewrite:
// a rewrite would put everything MediaMTX serves (its HTML player pages included) on this origin and drop the response
// headers below. AIV_NEXT_CPUS caps build workers (experimental.cpus).

function origin(name, fallback) {
  const value = (process.env[name] || fallback).replace(/\/+$/, "");
  if (!/^https?:\/\/[^/@\s]+$/.test(value)) {
    throw new Error(`${name} must be an origin such as ${fallback} (no path, no credentials)`);
  }
  return value;
}

const apiOrigin = origin("AIV_API_ORIGIN", "http://127.0.0.1:8000");
// The Super Admin (platform) API is a SEPARATE service: /admin-api/* is proxied to it so the __Host-aiv_adm cookie and
// the X-AIV-Admin CSRF header stay same-origin, exactly as /api/* is for the tenant API. It never shares the tenant API
// origin, cookie or session table.
const adminApiOrigin = origin("AIV_ADMIN_API_ORIGIN", "http://127.0.0.1:8010");
const cpus = process.env.AIV_NEXT_CPUS ? Number(process.env.AIV_NEXT_CPUS) : undefined;

const securityHeaders = [
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "same-origin" },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "Cross-Origin-Opener-Policy", value: "same-origin" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
];

/** @type {import('next').NextConfig} */
const config = {
  poweredByHeader: false,
  reactStrictMode: true,
  // next dev would otherwise write an AGENTS.md into the app when it detects a coding agent
  agentRules: false,
  images: { unoptimized: true },
  experimental: cpus ? { cpus } : {},
  async rewrites() {
    return [
      { source: "/api/:path*", destination: `${apiOrigin}/api/:path*` },
      { source: "/admin-api/:path*", destination: `${adminApiOrigin}/admin/v1/:path*` },
    ];
  },
  async redirects() {
    return [{ source: "/", destination: "/dashboard", permanent: false }];
  },
  async headers() {
    // API responses carry the API's own headers (Next drops these for proxied routes anyway); pages get these, and
    // anything else under /media (the WHEP route handlers set the same headers themselves) at least nosniff and no
    // framing.
    return [
      { source: "/((?!api/|admin-api/|media/).*)", headers: securityHeaders },
      {
        source: "/media/:rest*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Referrer-Policy", value: "no-referrer" },
        ],
      },
    ];
  },
};

export default config;
