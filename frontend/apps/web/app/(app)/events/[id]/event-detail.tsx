"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { EventStatusBadge, SeverityBadge } from "@/components/status";
import {
  Alert,
  Button,
  Card,
  DescriptionList,
  EmptyState,
  ErrorState,
  FormError,
  LinkButton,
  LoadingState,
  PageHeader,
} from "@/components/ui";
import { type ApiError, api, eventSnapshotUrl, toApiError } from "@/lib/api";
import { serverNow } from "@/lib/clock";
import { eventLabel, formatConfidence, shortSha } from "@/lib/events";
import { formatDateTime, formatRelative } from "@/lib/format";
import { useSession } from "@/lib/session";
import type { AiEvent } from "@/lib/types";
import { useApiData } from "@/lib/use-api";

type Action = "acknowledge" | "resolve";

function Snapshot({ event, canEvidence }: { event: AiEvent; canEvidence: boolean }) {
  const [failed, setFailed] = useState(false);
  if (!event.has_snapshot) {
    return (
      <div className="flex aspect-video w-full items-center justify-center rounded-md bg-neutral-100 px-4 text-center">
        <p className="text-sm text-ink/70">No snapshot for this event</p>
      </div>
    );
  }
  if (!canEvidence) {
    return (
      <div className="flex aspect-video w-full flex-col items-center justify-center gap-1 rounded-md bg-neutral-100 px-4 text-center">
        <p className="text-sm font-medium text-ink">No evidence access</p>
        <p className="max-w-sm text-sm text-ink/70">
          A snapshot was saved with this event, but your role cannot view evidence. Ask a security operator or an admin
          if you need to see it.
        </p>
      </div>
    );
  }
  if (failed) {
    return (
      <div
        role="alert"
        className="flex aspect-video w-full items-center justify-center rounded-md bg-neutral-100 px-4 text-center"
      >
        <p className="text-sm text-ink/70">The snapshot could not be loaded.</p>
      </div>
    );
  }
  return (
    // the snapshot is served by the API on this origin with the session cookie; next/image would add nothing here
    // biome-ignore lint/performance/noImgElement: evidence image from the same-origin API, not an optimisable asset
    <img
      src={eventSnapshotUrl(event.id)}
      alt="Event snapshot"
      className="w-full rounded-md bg-neutral-900 object-contain"
      onError={() => setFailed(true)}
    />
  );
}

export function EventDetail({ eventId }: { eventId: string }) {
  const { can } = useSession();
  const event = useApiData(`event:${eventId}`, (s) => api.getEvent(eventId, s), { refreshMs: 30000 });
  const [busy, setBusy] = useState<Action | null>(null);
  const [actionError, setActionError] = useState<ApiError | null>(null);
  const [done, setDone] = useState<Action | null>(null);
  const resolveButton = useRef<HTMLButtonElement>(null);

  // acknowledging removes its button: keep keyboard focus on the next action
  useEffect(() => {
    if (done === "acknowledge") resolveButton.current?.focus();
  }, [done]);

  if (event.loading) return <LoadingState label="Loading event…" />;
  if (event.error && !event.data) {
    // a malformed id answers 422; a missing id and another company's event both answer 404
    if (event.error.status === 404 || event.error.status === 422) {
      return (
        <Card>
          <EmptyState
            title="Event not found"
            description="This event does not exist or you do not have access to it."
            action={<LinkButton href="/events">Back to events</LinkButton>}
          />
        </Card>
      );
    }
    return (
      <Card>
        <ErrorState error={event.error} onRetry={event.reload} />
      </Card>
    );
  }
  const ev = event.data;
  if (!ev) return null;
  const canAck = can("event.ack");

  async function run(action: Action) {
    setBusy(action);
    setActionError(null);
    setDone(null);
    try {
      const result = action === "acknowledge" ? await api.acknowledgeEvent(eventId) : await api.resolveEvent(eventId);
      const now = new Date(serverNow()).toISOString();
      event.mutate((e) =>
        e
          ? {
              ...e,
              status: result.status,
              acknowledged_at: e.acknowledged_at ?? now,
              resolved_at: result.status === "resolved" ? (e.resolved_at ?? now) : e.resolved_at,
            }
          : e,
      );
      setDone(action);
    } catch (err) {
      setActionError(toApiError(err));
    } finally {
      setBusy(null);
      // the stored times (and a status changed by someone else) come from the server
      event.reload();
    }
  }

  return (
    <>
      <PageHeader
        back={{ href: "/events", label: "Events" }}
        title={eventLabel(ev.type)}
        description={
          <span className="inline-flex flex-wrap items-center gap-2">
            <span data-testid="event-status">
              <EventStatusBadge status={ev.status} />
            </span>
            <span>
              {ev.camera_name} · {formatRelative(ev.occurred_at)}
            </span>
          </span>
        }
        actions={
          canAck ? (
            <>
              {ev.status === "open" ? (
                <Button
                  variant="secondary"
                  onClick={() => run("acknowledge")}
                  loading={busy === "acknowledge"}
                  disabled={busy !== null}
                >
                  Acknowledge
                </Button>
              ) : null}
              {ev.status === "open" || ev.status === "acknowledged" ? (
                <Button
                  ref={resolveButton}
                  onClick={() => run("resolve")}
                  loading={busy === "resolve"}
                  disabled={busy !== null}
                >
                  Resolve
                </Button>
              ) : null}
            </>
          ) : null
        }
      />

      {actionError ? (
        <div className="mb-4">
          <FormError error={actionError} />
        </div>
      ) : done ? (
        <Alert tone="success" className="mb-4">
          {done === "acknowledge" ? "Event acknowledged." : "Event resolved."}
        </Alert>
      ) : null}

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <div className="xl:col-span-2">
          <Card title="Snapshot">
            <Snapshot event={ev} canEvidence={can("evidence.read")} />
          </Card>
        </div>
        <Card title="Details">
          <DescriptionList
            items={[
              {
                label: "Camera",
                value: (
                  <Link href={`/cameras/${ev.camera_id}`} className="text-brand-700 hover:underline">
                    {ev.camera_name}
                  </Link>
                ),
              },
              {
                label: "Time",
                value: <time dateTime={ev.occurred_at}>{formatDateTime(ev.occurred_at)}</time>,
              },
              { label: "Severity", value: <SeverityBadge severity={ev.severity} /> },
              { label: "Confidence", value: formatConfidence(ev.peak_confidence) },
              {
                label: "Model",
                value: (
                  <code className="font-mono text-xs" title={ev.model_sha256}>
                    {shortSha(ev.model_sha256)}
                  </code>
                ),
              },
              { label: "Configuration", value: `version ${ev.config_version}` },
              { label: "Acknowledged", value: ev.acknowledged_at ? formatDateTime(ev.acknowledged_at) : "Not yet" },
              { label: "Resolved", value: ev.resolved_at ? formatDateTime(ev.resolved_at) : "Not yet" },
            ]}
          />
        </Card>
      </div>
    </>
  );
}
