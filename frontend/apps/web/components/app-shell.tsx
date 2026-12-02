"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { type ReactNode, useCallback, useEffect, useRef, useState } from "react";
import { type ApiError, toApiError } from "@/lib/api";
import { ROLE_LABELS } from "@/lib/format";
import { isActive, NAV_ITEMS } from "@/lib/nav";
import { useSession } from "@/lib/session";
import { BrandMark, CloseIcon, MenuIcon, NavGlyph, SignOutIcon } from "./icons";
import { NotificationBell } from "./notification-bell";
import { Alert, Button, cx, Spinner } from "./ui";

function Brand() {
  return (
    <Link href="/dashboard" className="flex items-center gap-2.5 rounded-md">
      <BrandMark className="size-8" />
      <span className="text-[15px] leading-tight font-semibold text-ink">
        Technobren
        <span className="block text-xs font-medium tracking-wide text-brand-600 uppercase">AI Vision</span>
      </span>
    </Link>
  );
}

function SideNav({ onNavigate }: { onNavigate?: () => void }) {
  const pathname = usePathname();
  const { can } = useSession();
  return (
    <nav aria-label="Main" className="flex flex-col gap-1">
      {NAV_ITEMS.filter((item) => can(item.permission)).map((item) => {
        const active = isActive(pathname, item.href);
        return (
          <Link
            key={item.href}
            href={item.href}
            onClick={onNavigate}
            aria-current={active ? "page" : undefined}
            className={cx(
              "flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors",
              active ? "bg-brand-50 text-brand-700" : "text-ink/80 hover:bg-neutral-100 hover:text-ink",
            )}
          >
            <NavGlyph icon={item.icon} className={cx("size-5", active ? "text-brand-600" : "text-ink/50")} />
            {item.label}
          </Link>
        );
      })}
    </nav>
  );
}

function initials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  const letters = parts.length > 1 ? parts[0][0] + parts[parts.length - 1][0] : (parts[0] ?? "?").slice(0, 2);
  return letters.toUpperCase();
}

function UserMenu({ busy, onSignOut }: { busy: boolean; onSignOut: () => void }) {
  const { session } = useSession();
  return (
    <div className="flex items-center gap-3">
      <div className="hidden text-right sm:block">
        <p className="max-w-48 truncate text-sm font-medium text-ink">{session.user.display_name}</p>
        <p className="max-w-48 truncate text-xs text-ink/60">
          {ROLE_LABELS[session.membership.role] ?? session.membership.role}
        </p>
      </div>
      <span
        className="flex size-9 shrink-0 items-center justify-center rounded-full bg-brand-100 text-sm font-semibold text-brand-800"
        title={session.user.email}
        aria-hidden="true"
      >
        {initials(session.user.display_name || session.user.email)}
      </span>
      <button
        type="button"
        onClick={onSignOut}
        disabled={busy}
        aria-busy={busy || undefined}
        className="inline-flex h-9 items-center gap-2 rounded-md border border-line px-3 text-sm font-medium text-ink hover:bg-neutral-50"
      >
        {busy ? <Spinner className="size-4" /> : <SignOutIcon className="size-4" />}
        <span>Sign out</span>
      </button>
    </div>
  );
}

/** Breakpoint (Tailwind lg) from which the sidebar is always shown and the mobile drawer is not used. */
const DESKTOP_QUERY = "(min-width: 64rem)";
const FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]), [tabindex]:not([tabindex="-1"])';

export function AppShell({ children }: { children: ReactNode }) {
  const { session, signOut, can } = useSession();
  const pathname = usePathname();
  const [menuOpen, setMenuOpen] = useState(false);
  const [signingOut, setSigningOut] = useState(false);
  const [signOutError, setSignOutError] = useState<ApiError | null>(null);
  const openButton = useRef<HTMLButtonElement>(null);
  const closeButton = useRef<HTMLButtonElement>(null);
  const drawer = useRef<HTMLDivElement>(null);
  const wasOpen = useRef(false);

  const doSignOut = useCallback(async () => {
    setSigningOut(true);
    setSignOutError(null);
    try {
      await signOut(); // navigates away on success
    } catch (err) {
      setSignOutError(toApiError(err));
      setSigningOut(false);
    }
  }, [signOut]);

  // close the mobile menu after navigation
  useEffect(() => {
    if (pathname) setMenuOpen(false);
  }, [pathname]);

  // The drawer is modal: the page behind it is inert (no focus, no clicks, hidden from assistive technology), focus
  // moves to its close button when it opens and back to the menu button when it closes, Tab stays inside it and
  // Escape closes it. Growing the window to the desktop layout closes it, because the drawer is not shown there.
  useEffect(() => {
    if (menuOpen) {
      wasOpen.current = true;
      closeButton.current?.focus();
    } else if (wasOpen.current) {
      wasOpen.current = false;
      // focus went with the closed drawer (to the body): give it back to the menu button
      const active = document.activeElement;
      if (!active || active === document.body) openButton.current?.focus();
    }
  }, [menuOpen]);

  useEffect(() => {
    if (!menuOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        setMenuOpen(false);
        return;
      }
      const panel = drawer.current;
      if (e.key !== "Tab" || !panel) return;
      const focusable = Array.from(panel.querySelectorAll<HTMLElement>(FOCUSABLE));
      if (focusable.length === 0) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      const active = document.activeElement;
      if (e.shiftKey && (active === first || !panel.contains(active))) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && (active === last || !panel.contains(active))) {
        e.preventDefault();
        first.focus();
      }
    };
    const desktop = window.matchMedia(DESKTOP_QUERY);
    const onBreakpoint = () => {
      if (desktop.matches) setMenuOpen(false);
    };
    document.addEventListener("keydown", onKey);
    desktop.addEventListener("change", onBreakpoint);
    return () => {
      document.removeEventListener("keydown", onKey);
      desktop.removeEventListener("change", onBreakpoint);
    };
  }, [menuOpen]);

  const closeMenu = () => setMenuOpen(false);

  return (
    <div className="min-h-screen">
      <a
        href="#main"
        inert={menuOpen}
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-md focus:bg-white focus:px-3 focus:py-2 focus:shadow"
      >
        Skip to content
      </a>

      {/* desktop sidebar */}
      <aside
        className="fixed inset-y-0 left-0 z-30 hidden w-60 flex-col border-r border-line bg-white lg:flex"
        inert={menuOpen}
      >
        <div className="px-5 py-5">
          <Brand />
        </div>
        <div className="flex-1 overflow-y-auto px-3">
          <SideNav />
        </div>
        <div className="border-t border-line px-5 py-4 text-xs text-ink/60">
          <p className="truncate font-medium text-ink/80">{session.tenant.name}</p>
          <p className="truncate">Ref {session.tenant.ref}</p>
        </div>
      </aside>

      {/* mobile drawer */}
      {menuOpen ? (
        <div className="fixed inset-0 z-40 lg:hidden">
          <button
            type="button"
            aria-label="Close menu"
            tabIndex={-1}
            className="absolute inset-0 h-full w-full bg-black/40"
            onClick={closeMenu}
          />
          <div
            ref={drawer}
            id="mobile-menu"
            className="absolute inset-y-0 left-0 flex w-72 max-w-[85vw] flex-col bg-white shadow-xl"
            role="dialog"
            aria-modal="true"
            aria-label="Menu"
          >
            <div className="flex items-center justify-between px-4 py-4">
              <Brand />
              <button
                ref={closeButton}
                type="button"
                onClick={closeMenu}
                className="rounded-md p-2 text-ink/70 hover:bg-neutral-100"
                aria-label="Close menu"
              >
                <CloseIcon />
              </button>
            </div>
            <div className="flex-1 overflow-y-auto px-3">
              <SideNav onNavigate={() => setMenuOpen(false)} />
            </div>
            <div className="border-t border-line px-4 py-4 text-xs text-ink/60">
              <p className="truncate font-medium text-ink/80">{session.tenant.name}</p>
              <p className="truncate">{session.user.email}</p>
            </div>
          </div>
        </div>
      ) : null}

      <div className="lg:pl-60" inert={menuOpen}>
        <header className="sticky top-0 z-20 flex h-16 items-center gap-3 border-b border-line bg-white/95 px-4 backdrop-blur sm:px-6">
          <button
            ref={openButton}
            type="button"
            className="-ml-1 rounded-md p-2 text-ink/80 hover:bg-neutral-100 lg:hidden"
            aria-label="Open menu"
            aria-expanded={menuOpen}
            aria-controls="mobile-menu"
            onClick={() => setMenuOpen(true)}
          >
            <MenuIcon />
          </button>
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-semibold text-ink" data-testid="tenant-name">
              {session.tenant.name}
            </p>
            <p className="hidden truncate text-xs text-ink/60 sm:block">{session.user.email}</p>
          </div>
          {can("notification.read") ? <NotificationBell /> : null}
          <UserMenu busy={signingOut} onSignOut={doSignOut} />
        </header>
        <main id="main" className="mx-auto w-full max-w-6xl px-4 py-6 sm:px-6 lg:py-8">
          {signOutError ? (
            <Alert tone="error" className="mb-6" title="You are still signed in">
              <p data-testid="sign-out-error">Signing out did not finish: {signOutError.userMessage}</p>
              <div className="mt-2 flex flex-wrap gap-2">
                <Button size="sm" onClick={doSignOut} loading={signingOut}>
                  Try signing out again
                </Button>
                <Button size="sm" variant="ghost" onClick={() => setSignOutError(null)}>
                  Dismiss
                </Button>
              </div>
            </Alert>
          ) : null}
          {session.tenant.status !== "active" ? (
            <Alert tone="warning" className="mb-6" title={`This account is ${session.tenant.status}.`}>
              Some actions may be unavailable. Your recorder keeps recording locally.
            </Alert>
          ) : null}
          {children}
        </main>
      </div>
    </div>
  );
}
