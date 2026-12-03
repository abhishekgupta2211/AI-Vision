"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { type ReactNode, useState } from "react";
import { ErrorState, LoadingState, Spinner } from "@/components/ui";
import type { AdminApiError } from "@/lib/admin-api";
import { useAdminSession } from "./admin-session";

// The platform console is deliberately NOT the customer app: a graphite top bar, its own mark and a "Super Admin" badge
// so no operator confuses it with a tenant's view. It never shows camera, live, event or video UI by design.

/** Distinct graphite platform mark (not the red customer BrandMark). */
export function AdminMark({ className }: { className?: string }) {
  return (
    <svg className={className ?? "size-8"} viewBox="0 0 32 32" aria-hidden="true">
      <rect width="32" height="32" rx="7" fill="#1f2937" />
      <path d="M16 5 25 9v7c0 5.2-3.7 9-9 11-5.3-2-9-5.8-9-11V9l9-4Z" fill="none" stroke="#e5e7eb" strokeWidth="2" />
      <path
        d="M12 16.2 15 19l5-6"
        fill="none"
        stroke="#e5e7eb"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function PlatformWordmark() {
  return (
    <span className="flex items-center gap-2.5">
      <AdminMark className="size-8 shrink-0" />
      <span className="leading-tight">
        <span className="block text-[15px] font-semibold text-white">Technobren Platform</span>
        <span className="block text-xs font-medium tracking-wide text-amber-300 uppercase">Super Admin</span>
      </span>
    </span>
  );
}

/** Centered wrapper for the sign-in / activate / enrol pages: a graphite frame around a light card. */
export function AdminAuthShell({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col bg-neutral-900">
      <header className="flex items-center gap-3 px-4 py-5 sm:px-8">
        <PlatformWordmark />
      </header>
      <main className="flex flex-1 items-start justify-center px-4 pt-4 pb-16 sm:items-center sm:pt-0">
        <div className="w-full max-w-md">
          <div className="rounded-xl border border-neutral-800 bg-white p-6 shadow-xl sm:p-8">{children}</div>
          <p className="mt-4 text-center text-xs text-neutral-400">
            Platform operator console. Shows aggregate and account data only — never tenant video.
          </p>
        </div>
      </main>
    </div>
  );
}

const NAV = [
  { href: "/admin", label: "Overview" },
  { href: "/admin/tenants", label: "Tenants" },
] as const;

function navActive(pathname: string, href: string): boolean {
  if (href === "/admin") return pathname === "/admin";
  return pathname === href || pathname.startsWith(`${href}/`);
}

/** The authenticated platform shell: graphite top bar with nav, operator email and a Logout button. */
export function AdminShell({ children }: { children: ReactNode }) {
  const pathname = usePathname() ?? "";
  const { session, signOut } = useAdminSession();
  const [signingOut, setSigningOut] = useState(false);

  async function onSignOut() {
    setSigningOut(true);
    await signOut(); // navigates away; never rejects
  }

  return (
    <div className="min-h-screen bg-canvas">
      <a
        href="#admin-main"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-md focus:bg-white focus:px-3 focus:py-2 focus:shadow"
      >
        Skip to content
      </a>
      <header className="bg-neutral-900 text-neutral-100">
        <div className="mx-auto w-full max-w-6xl px-4 sm:px-6">
          <div className="flex h-16 items-center justify-between gap-3">
            <Link href="/admin" className="rounded-md">
              <PlatformWordmark />
            </Link>
            <div className="flex items-center gap-3">
              <span
                className="hidden max-w-48 truncate text-sm text-neutral-300 sm:block"
                title={session.admin_user.email}
              >
                {session.admin_user.email}
              </span>
              <button
                type="button"
                onClick={onSignOut}
                disabled={signingOut}
                aria-busy={signingOut || undefined}
                className="inline-flex h-9 items-center gap-2 rounded-md border border-neutral-700 px-3 text-sm font-medium text-neutral-100 hover:bg-neutral-800 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {signingOut ? <Spinner className="size-4" /> : null}
                <span>Log out</span>
              </button>
            </div>
          </div>
          <nav aria-label="Platform" className="-mb-px flex gap-1 overflow-x-auto">
            {NAV.map((item) => {
              const active = navActive(pathname, item.href);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  aria-current={active ? "page" : undefined}
                  className={
                    active
                      ? "border-b-2 border-amber-300 px-3 py-2.5 text-sm font-semibold text-white"
                      : "border-b-2 border-transparent px-3 py-2.5 text-sm font-medium text-neutral-400 hover:text-neutral-100"
                  }
                >
                  {item.label}
                </Link>
              );
            })}
          </nav>
        </div>
      </header>
      <main id="admin-main" className="mx-auto w-full max-w-6xl px-4 py-6 sm:px-6 lg:py-8">
        {children}
      </main>
    </div>
  );
}

/** Transient full-page frames shown by the layout while the session loads or fails. */
export function AdminFullPage({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col bg-canvas">
      <header className="flex items-center gap-3 bg-neutral-900 px-4 py-4 sm:px-8">
        <PlatformWordmark />
      </header>
      <div className="flex flex-1 items-center justify-center px-4">{children}</div>
    </div>
  );
}

export function AdminLoading({ label = "Loading the platform console…" }: { label?: string }) {
  return <LoadingState label={label} />;
}

export function AdminErrorScreen({ error, onRetry }: { error: AdminApiError; onRetry: () => void }) {
  return <ErrorState error={error} onRetry={onRetry} title="The platform console could not be loaded" />;
}
