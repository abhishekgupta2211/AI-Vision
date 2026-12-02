"use client";

import Link from "next/link";
import { useState } from "react";
import { ForwardingSwitch, RenameCameraDialog } from "@/components/camera-controls";
import { DeviceStatusBadge } from "@/components/status";
import {
  Alert,
  Button,
  Card,
  DescriptionList,
  EmptyState,
  ErrorState,
  LinkButton,
  LoadingState,
  PageHeader,
} from "@/components/ui";
import { WhepPlayer } from "@/components/whep-player";
import { type ApiError, api } from "@/lib/api";
import { formatDateTime, formatRelative, formatResolution } from "@/lib/format";
import { useSession } from "@/lib/session";
import { useApiData } from "@/lib/use-api";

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
