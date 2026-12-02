"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useId, useRef, useState } from "react";
import { type ApiError, api, toApiError } from "@/lib/api";
import type { AppNotification } from "@/lib/types";
import { useApiData } from "@/lib/use-api";
import { BellIcon } from "./icons";
import { markRead, NotificationItems, useNotificationsChanged, withRead } from "./notifications";
import { Alert, Button, Spinner } from "./ui";

const PANEL_ITEMS = 10;
const REFRESH_MS = 15000;

/**
 * Header bell for in-app notifications: the unread count (polled every 15 s while the tab is visible) and a panel with
 * the latest notifications. Following one marks it read; Escape, a click outside or moving focus out closes the panel.
 */
export function NotificationBell() {
  const pathname = usePathname();
  const list = useApiData("notifications:bell", (s) => api.listNotifications(PANEL_ITEMS, s), {
    refreshMs: REFRESH_MS,
  });
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const wrapper = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  const panelId = useId();

  useNotificationsChanged(list.reload);

  // a navigation closes the panel
  useEffect(() => {
    if (pathname) setOpen(false);
  }, [pathname]);

  useEffect(() => {
    if (!open) return;
    panel.current?.focus();
    const root = wrapper.current;
    const onPointer = (e: PointerEvent) => {
      if (root && e.target instanceof Node && !root.contains(e.target)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      e.preventDefault();
      setOpen(false);
      button.current?.focus();
    };
    // Tab past the panel closes it (focus moving to nothing, such as switching windows, does not)
    const onFocusOut = (e: FocusEvent) => {
      const next = e.relatedTarget;
      if (root && next instanceof Node && !root.contains(next)) setOpen(false);
    };
    document.addEventListener("pointerdown", onPointer);
    document.addEventListener("keydown", onKey);
    root?.addEventListener("focusout", onFocusOut);
    return () => {
      document.removeEventListener("pointerdown", onPointer);
      document.removeEventListener("keydown", onKey);
      root?.removeEventListener("focusout", onFocusOut);
    };
  }, [open]);

  const unread = list.data?.unread ?? 0;
  const label = unread > 0 ? `Notifications, ${unread} unread` : "Notifications";
  const items = list.data?.items.slice(0, PANEL_ITEMS) ?? [];

  function toggle() {
    const next = !open;
    setOpen(next);
    setError(null);
    if (next) list.reload();
  }

  function openItem(n: AppNotification) {
    setOpen(false);
    if (n.read) return;
    list.mutate((d) => withRead(d, [n.id]));
    markRead({ ids: [n.id] }).catch(() => list.reload());
  }

  async function markAll() {
    setBusy(true);
    setError(null);
    try {
      await markRead({ all: true });
      list.mutate((d) => withRead(d, "all"));
    } catch (err) {
      setError(toApiError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div ref={wrapper} className="sm:relative">
      <button
        ref={button}
        type="button"
        aria-label={label}
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-controls={open ? panelId : undefined}
        onClick={toggle}
        data-testid="notification-bell"
        className="relative flex size-9 items-center justify-center rounded-md text-ink/80 hover:bg-neutral-100"
      >
        <BellIcon />
        {unread > 0 ? (
          <span
            aria-hidden="true"
            data-testid="notification-count"
            className="absolute -top-0.5 -right-0.5 flex h-4.5 min-w-4.5 items-center justify-center rounded-full bg-brand-600 px-1 text-[10px] leading-none font-semibold text-white"
          >
            {unread > 9 ? "9+" : unread}
          </span>
        ) : null}
      </button>

      {open ? (
        <div
          ref={panel}
          id={panelId}
          role="dialog"
          aria-label="Notifications"
          tabIndex={-1}
          className="absolute inset-x-4 top-full z-30 mt-2 flex max-h-[min(36rem,calc(100vh-6rem))] flex-col overflow-hidden rounded-lg border border-line bg-white shadow-xl focus:outline-none sm:inset-x-auto sm:right-0 sm:w-96"
        >
          <div className="flex items-center justify-between gap-3 border-b border-line px-4 py-3">
            <h2 className="text-base font-semibold text-ink">Notifications</h2>
            <Button variant="ghost" size="sm" onClick={markAll} disabled={unread === 0} loading={busy}>
              Mark all as read
            </Button>
          </div>
          {error ? (
            <Alert tone="error" className="m-3">
              {error.userMessage}
            </Alert>
          ) : null}
          <div className="min-h-0 flex-1 overflow-y-auto">
            {list.data ? (
              items.length ? (
                <NotificationItems items={items} onOpen={openItem} dense />
              ) : (
                <p className="px-4 py-8 text-center text-sm text-ink/60">No notifications yet.</p>
              )
            ) : list.error ? (
              <p className="px-4 py-8 text-center text-sm text-ink/70">
                Notifications could not be loaded ({list.error.code}).
              </p>
            ) : (
              <div className="flex justify-center py-8 text-ink/40">
                <Spinner />
              </div>
            )}
          </div>
          <div className="border-t border-line px-4 py-2.5 text-center">
            <Link
              href="/notifications"
              onClick={() => setOpen(false)}
              className="text-sm font-medium text-brand-700 hover:underline"
            >
              View all notifications
            </Link>
          </div>
        </div>
      ) : null}
    </div>
  );
}
