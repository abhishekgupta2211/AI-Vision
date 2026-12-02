"use client";

import Link from "next/link";
import { useEffect, useRef } from "react";
import { api } from "@/lib/api";
import { formatDateTime, formatRelative } from "@/lib/format";
import type { AppNotification, NotificationList } from "@/lib/types";
import { cx } from "./ui";

/** Fired on window after this tab marked notifications read, so the bell and the notifications page stay in step. */
const CHANGED = "aiv:notifications-changed";

export function announceNotificationsChanged(): void {
  if (typeof window !== "undefined") window.dispatchEvent(new Event(CHANGED));
}

export function useNotificationsChanged(onChange: () => void): void {
  const ref = useRef(onChange);
  useEffect(() => {
    ref.current = onChange;
  });
  useEffect(() => {
    const handler = () => ref.current();
    window.addEventListener(CHANGED, handler);
    return () => window.removeEventListener(CHANGED, handler);
  }, []);
}

/** The list with these notifications (or all of them) shown as read. */
export function withRead(
  list: NotificationList | undefined,
  ids: readonly string[] | "all",
): NotificationList | undefined {
  if (!list) return list;
  if (ids === "all") return { items: list.items.map((n) => (n.read ? n : { ...n, read: true })), unread: 0 };
  const marked = new Set(ids);
  let newlyRead = 0;
  const items = list.items.map((n) => {
    if (n.read || !marked.has(n.id)) return n;
    newlyRead += 1;
    return { ...n, read: true };
  });
  return { items, unread: Math.max(0, list.unread - newlyRead) };
}

/** Marks notifications read on the server; the other notification views reload afterwards. */
export async function markRead(target: { ids: string[] } | { all: true }): Promise<void> {
  await api.markNotificationsRead(target);
  announceNotificationsChanged();
}

export function notificationHref(n: AppNotification): string {
  return n.event_id ? `/events/${n.event_id}` : "/events";
}

export function NotificationItems({
  items,
  onOpen,
  dense = false,
}: {
  items: readonly AppNotification[];
  /** Called when a notification is followed (before the navigation). */
  onOpen: (notification: AppNotification) => void;
  dense?: boolean;
}) {
  return (
    <ul className="divide-y divide-line">
      {items.map((n) => (
        <li key={n.id}>
          <Link
            href={notificationHref(n)}
            onClick={() => onOpen(n)}
            data-testid="notification-item"
            data-read={n.read ? "true" : "false"}
            className={cx(
              "flex gap-3 hover:bg-neutral-50 focus-visible:bg-neutral-50",
              dense ? "px-4 py-3" : "px-4 py-3.5",
              n.read ? "" : "bg-brand-50/50",
            )}
          >
            <span
              aria-hidden="true"
              className={cx("mt-1.5 size-2 shrink-0 rounded-full", n.read ? "bg-transparent" : "bg-brand-600")}
            />
            <span className="min-w-0 flex-1">
              {n.read ? null : <span className="sr-only">Unread: </span>}
              <span className={cx("block text-sm text-ink", n.read ? "font-normal" : "font-semibold")}>{n.title}</span>
              {n.body ? (
                <span className={cx("block text-sm break-words text-ink/70", dense ? "line-clamp-2" : "")}>
                  {n.body}
                </span>
              ) : null}
              <time dateTime={n.created_at} title={formatDateTime(n.created_at)} className="block text-xs text-ink/50">
                {formatRelative(n.created_at)}
              </time>
            </span>
          </Link>
        </li>
      ))}
    </ul>
  );
}
