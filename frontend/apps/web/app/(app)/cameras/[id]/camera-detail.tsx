"use client";

import Link from "next/link";
import { useState } from "react";
import { ForwardingSwitch, RenameCameraDialog } from "@/components/camera-controls";
import { DeviceStatusBadge, EventStatusBadge } from "@/components/status";
import {
  Alert,
  Badge,
  Button,
  Card,
  DescriptionList,
  EmptyState,
  ErrorState,
  LinkButton,
  LoadingState,
  PageHeader,
  Spinner,
} from "@/components/ui";
import { WhepPlayer } from "@/components/whep-player";
import { type ApiError, api } from "@/lib/api";
import { eventLabel, moduleLabel } from "@/lib/events";
import { formatDateTime, formatRelative, formatResolution, plural } from "@/lib/format";
import { useSession } from "@/lib/session";
import { useApiData } from "@/lib/use-api";
import { moduleNeedsZone } from "@/lib/zone";

function AiSummary({ cameraId }: { cameraId: string }) {
  const ai = useApiData(`ai:${cameraId}`, (s) => api.getAiConfig(cameraId, s));
  const c = ai.data;
  return (
    <Card
      title="AI detection"
      actions={
        <LinkButton href={`/cameras/${cameraId}/ai`} variant="secondary" size="sm">
          Configure AI
        </LinkButton>
      }
    >
      {c ? (
        <DescriptionList
          items={[
            {
              label: "Status",
              value: (
                <span data-testid="ai-summary-state">
                  <Badge tone={c.enabled ? "green" : "gray"}>{c.enabled ? "On" : "Off"}</Badge>
                </span>
              ),
            },
            { label: "Detection", value: moduleLabel(c.module_key) },
            {
              label: "Zone",
              // a drawn zone limits both modules; without one, intrusion cannot run and person detection covers the
              // whole frame (lib/zone.ts moduleNeedsZone)
              value: c.zone?.length
                ? plural(c.zone.length, "point")
                : moduleNeedsZone(c.module_key)
                  ? "Not drawn"
                  : "Whole frame",
            },
            { label: "Configuration", value: c.config_version ? `version ${c.config_version}` : "Not saved yet" },
          ]}
        />
      ) : ai.error ? (
        <p className="text-sm text-red-700">The AI settings could not be loaded ({ai.error.code}).</p>
      ) : (
        <Spinner className="size-5 text-ink/40" />
      )}
    </Card>
  );
}

function RecentEvents({ cameraId }: { cameraId: string }) {
  const events = useApiData(`camera-events:${cameraId}`, (s) => api.listEvents({ cameraId, limit: 5 }, s), {
    refreshMs: 30000,
  });
  const items = events.data?.items ?? [];
  return (
    <Card
      title="Recent events"
      padded={false}
      actions={
        <Link
          href={`/events?camera=${encodeURIComponent(cameraId)}`}
          className="text-sm font-medium text-brand-700 hover:underline"
        >
          View all events
        </Link>
      }
    >
      {events.loading ? (
        <LoadingState label="Loading events…" />
      ) : events.error && !events.data ? (
        <ErrorState error={events.error} onRetry={events.reload} />
      ) : items.length === 0 ? (
        <p className="px-4 py-6 text-center text-sm text-ink/60">No events for this camera yet.</p>
      ) : (
        <ul className="divide-y divide-line">
          {items.map((e) => (
            <li key={e.id} data-testid="camera-event">
              <Link
                href={`/events/${e.id}`}
                className="flex items-center justify-between gap-3 px-4 py-3 hover:bg-neutral-50"
              >
                <span className="min-w-0">
                  <span className="block truncate text-sm font-medium text-ink">{eventLabel(e.type)}</span>
                  <time
                    dateTime={e.occurred_at}
                    title={formatDateTime(e.occurred_at)}
                    className="block text-xs text-ink/60"
                  >
                    {formatRelative(e.occurred_at)}
                  </time>
                </span>
                <EventStatusBadge status={e.status} />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

export function CameraDetail({ cameraId }: { cameraId: string }) {
  const { can } = useSession();
  const camera = useApiData(`camera:${cameraId}`, (s) => api.getCamera(cameraId, s));
  const recorderId = camera.data?.recorder_id ?? null;
  const siteId = camera.data?.site_id ?? null;
  const recorder = useApiData(recorderId && can("recorder.read") ? `recorder:${recorderId}` : null, (s) =>
    api.getRecorder(recorderId ?? "", s),
  );
  const site = useApiData(siteId ? `site:${siteId}` : null, (s) => api.getSite(siteId ?? "", s));
  const [renaming, setRenaming] = useState(false);
  const [actionError, setActionError] = useState<ApiError | null>(null);

  if (camera.loading) return <LoadingState label="Loading camera…" />;
  if (camera.error && !camera.data) {
    if (camera.error.status === 404) {
      return (
        <Card>
          <EmptyState
            title="Camera not found"
            description="This camera does not exist or you do not have access to it."
            action={<LinkButton href="/cameras">Back to cameras</LinkButton>}
          />
        </Card>
      );
    }
    return (
      <Card>
        <ErrorState error={camera.error} onRetry={camera.reload} />
      </Card>
    );
  }
  const cam = camera.data;
  if (!cam) return null;
  const canManage = can("camera.manage");

  return (
    <>
      <PageHeader
        back={{ href: "/cameras", label: "Cameras" }}
        title={cam.name}
        description={
          <span className="inline-flex flex-wrap items-center gap-2">
            <DeviceStatusBadge status={cam.status} />
            <span>
              {recorder.data?.name ?? "Recorder"} · channel {cam.channel_key}
            </span>
          </span>
        }
        actions={
          canManage ? (
            <Button variant="secondary" onClick={() => setRenaming(true)}>
              Rename
            </Button>
          ) : null
        }
      />

      {actionError ? (
        <Alert tone="error" className="mb-4" title="The change was not saved">
          {actionError.userMessage}
        </Alert>
      ) : null}

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <div className="xl:col-span-2">
          {can("live.view") ? (
            // switching forwarding starts a fresh player, so turning it on starts live view
            <WhepPlayer key={String(cam.forwarding_enabled)} cameraId={cam.id} cameraName={cam.name} />
          ) : (
            <Card>
              <EmptyState title="Live view is not available" description="Your role does not include live view." />
            </Card>
          )}
          {can("event.read") ? (
            <div className="mt-6">
              <RecentEvents cameraId={cam.id} />
            </div>
          ) : null}
        </div>

        <div className="flex flex-col gap-6">
          <Card title="Forwarding">
            <div className="flex items-start justify-between gap-4">
              <p className="text-sm text-ink/80">
                {cam.forwarding_enabled
                  ? "This camera is forwarded to the cloud for live view and AI."
                  : "This camera stays on the site. Turn forwarding on for live view and AI."}
              </p>
              <ForwardingSwitch
                camera={cam}
                disabled={!canManage}
                onChange={(saved) => {
                  setActionError(null);
                  camera.mutate(() => saved);
                }}
                onError={setActionError}
              />
            </div>
          </Card>

          {can("ai.read") ? <AiSummary cameraId={cam.id} /> : null}

          <Card title="Details">
            <DescriptionList
              items={[
                {
                  label: "Site",
                  value: site.data ? (
                    <Link href={`/sites/${site.data.id}`} className="text-brand-700 hover:underline">
                      {site.data.name}
                    </Link>
                  ) : (
                    "—"
                  ),
                },
                { label: "Recorder", value: recorder.data?.name ?? "—" },
                { label: "Channel", value: cam.channel_key },
                { label: "Stream profile", value: cam.profile === "main" ? "Main stream" : "Sub stream" },
                { label: "Resolution", value: formatResolution(cam) },
                { label: "Codec", value: cam.codec ? cam.codec.toUpperCase() : "—" },
                { label: "Input", value: cam.input_kind === "unknown" ? "—" : cam.input_kind },
                {
                  label: "Last seen",
                  value: <span title={formatDateTime(cam.last_seen_at)}>{formatRelative(cam.last_seen_at)}</span>,
                },
              ]}
            />
          </Card>

          {recorder.data ? (
            <Card title="Recorder">
              <DescriptionList
                items={[
                  { label: "Name", value: recorder.data.name },
                  { label: "Status", value: <DeviceStatusBadge status={recorder.data.status} /> },
                  {
                    label: "Model",
                    value: [recorder.data.vendor, recorder.data.model].filter(Boolean).join(" ") || "—",
                  },
                  { label: "Channels", value: recorder.data.channels.length },
                ]}
              />
            </Card>
          ) : null}
        </div>
      </div>

      <RenameCameraDialog
        camera={renaming ? cam : null}
        onClose={() => setRenaming(false)}
        onSaved={(saved) => {
          setRenaming(false);
          camera.mutate(() => saved);
        }}
      />
    </>
  );
}
