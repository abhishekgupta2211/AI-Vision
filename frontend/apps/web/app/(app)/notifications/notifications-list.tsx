"use client";

import { useState } from "react";
import { markRead, NotificationItems, useNotificationsChanged, withRead } from "@/components/notifications";
import { Alert, Button, Card, EmptyState, ErrorState, LinkButton, LoadingState, PageHeader } from "@/components/ui";
import { type ApiError, api, toApiError } from "@/lib/api";
import { useSession } from "@/lib/session";
import type { AppNotification } from "@/lib/types";
import { useApiData } from "@/lib/use-api";

const LIMIT = 100;

export function NotificationsList() {
  const { can } = useSession();
  const allowed = can("notification.read");
  const list = useApiData(allowed ? "notifications:page" : null, (s) => api.listNotifications(LIMIT, s), {
    refreshMs: 15000,
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  useNotificationsChanged(list.reload);

  const items = list.data?.items ?? [];
  const unread = list.data?.unread ?? 0;

  function openItem(n: AppNotification) {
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

  if (!allowed) {
    return (
      <>
        <PageHeader title="Notifications" />
        <Card>
          <EmptyState title="Notifications are not available" description="Your role does not include notifications." />
        </Card>
      </>
    );
  }

  return (
    <>
      <PageHeader
        title="Notifications"
        description={
          list.data
            ? unread > 0
              ? `${unread} unread. Notifications are created when AI detection reports an event.`
              : "You are all caught up. Notifications are created when AI detection reports an event."
            : "Alerts from AI detection on your cameras."
        }
        actions={
          <Button variant="secondary" onClick={markAll} disabled={!list.data || unread === 0} loading={busy}>
            Mark all as read
          </Button>
        }
      />

      {error ? (
        <Alert tone="error" className="mb-4" title="The notifications were not marked as read">
          {error.userMessage}
        </Alert>
      ) : null}

      <Card padded={false}>
        {list.loading ? (
          <LoadingState label="Loading notifications…" />
        ) : list.error && !list.data ? (
          <ErrorState error={list.error} onRetry={list.reload} />
        ) : items.length === 0 ? (
          <EmptyState
            title="No notifications yet"
            description="You are notified here when AI detection on one of your cameras reports an event."
            action={can("event.read") ? <LinkButton href="/events">View events</LinkButton> : null}
          />
        ) : (
          <NotificationItems items={items} onOpen={openItem} />
        )}
      </Card>
      {items.length >= LIMIT ? (
        <p className="mt-3 text-xs text-ink/60">Showing the latest {LIMIT} notifications.</p>
      ) : null}
    </>
  );
}
