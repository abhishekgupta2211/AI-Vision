"use client";

import Link from "next/link";
import { useState } from "react";
import { ForwardingSwitch, RenameCameraDialog } from "@/components/camera-controls";
import { DeviceStatusBadge } from "@/components/status";
import { Alert, Button, Card, EmptyState, ErrorState, LinkButton, LoadingState, PageHeader } from "@/components/ui";
import { type ApiError, api } from "@/lib/api";
import { formatResolution } from "@/lib/format";
import { useSession } from "@/lib/session";
import type { Camera, CameraListItem } from "@/lib/types";
import { useApiData } from "@/lib/use-api";

export function CamerasList() {
  const { can } = useSession();
  const cameras = useApiData("cameras", (s) => api.listCameras(s), { refreshMs: 30000 });
  const sites = useApiData("sites", (s) => api.listSites(s));
  const [renaming, setRenaming] = useState<CameraListItem | null>(null);
  const [actionError, setActionError] = useState<ApiError | null>(null);

  const siteName = new Map((sites.data?.items ?? []).map((s) => [s.id, s.name]));
  const items = cameras.data?.items ?? [];
  const canManage = can("camera.manage");
  const forwarding = items.filter((c) => c.forwarding_enabled).length;

  const update = (saved: Camera) =>
    cameras.mutate((d) => (d ? { items: d.items.map((c) => (c.id === saved.id ? { ...c, ...saved } : c)) } : d));

  return (
    <>
      <PageHeader
        title="Cameras"
        description={
          items.length
            ? `${items.length} cameras, ${forwarding} forwarding to the cloud. Only forwarded cameras use bandwidth, live view and AI.`
            : "Recorder channels reported by your edge devices."
        }
      />

      {actionError ? (
        <Alert tone="error" className="mb-4" title="The change was not saved">
          {actionError.userMessage}
        </Alert>
      ) : null}

      <Card padded={false}>
        {cameras.loading ? (
          <LoadingState label="Loading cameras…" />
        ) : cameras.error && !cameras.data ? (
          <ErrorState error={cameras.error} onRetry={cameras.reload} />
        ) : items.length === 0 ? (
          <EmptyState
            title="No cameras yet"
            description="Cameras appear when a paired edge device reports its recorder and channels."
            action={can("edge.pair") ? <LinkButton href="/edges/pair">Pair an edge</LinkButton> : null}
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[48rem] text-left text-sm">
              <caption className="sr-only">Cameras</caption>
              <thead className="border-b border-line bg-neutral-50 text-xs tracking-wide text-ink/60 uppercase">
                <tr>
                  <th scope="col" className="px-4 py-2.5 font-medium">
                    Camera
                  </th>
                  <th scope="col" className="px-4 py-2.5 font-medium">
                    Recorder
                  </th>
                  <th scope="col" className="px-4 py-2.5 font-medium">
                    Status
                  </th>
                  <th scope="col" className="px-4 py-2.5 font-medium">
                    Resolution
                  </th>
                  <th scope="col" className="px-4 py-2.5 font-medium">
                    Forwarding
                  </th>
                  <th scope="col" className="px-4 py-2.5 text-right font-medium">
                    <span className="sr-only">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {items.map((cam) => (
                  <tr key={cam.id} data-testid="camera-row" className="hover:bg-neutral-50/60">
                    <td className="px-4 py-3">
                      <Link
                        href={`/cameras/${cam.id}`}
                        className="font-medium text-ink hover:text-brand-700 hover:underline"
                      >
                        {cam.name}
                      </Link>
                      <p className="text-xs text-ink/60">{siteName.get(cam.site_id) ?? ""}</p>
                    </td>
                    <td className="px-4 py-3 text-ink/80">
                      {cam.recorder_name}
                      <span className="block text-xs text-ink/50">Channel {cam.channel_key}</span>
                    </td>
                    <td className="px-4 py-3">
                      <DeviceStatusBadge status={cam.status} />
                    </td>
                    <td className="px-4 py-3 text-ink/80 tabular-nums">
                      {formatResolution(cam)}
                      {cam.codec ? <span className="block text-xs text-ink/50 uppercase">{cam.codec}</span> : null}
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-2">
                        <ForwardingSwitch
                          camera={cam}
                          disabled={!canManage}
                          onChange={(saved) => {
                            setActionError(null);
                            update(saved);
                          }}
                          onError={setActionError}
                        />
                        <span className="text-xs text-ink/60">{cam.forwarding_enabled ? "On" : "Off"}</span>
                      </div>
                    </td>
                    <td className="px-4 py-3 text-right">
                      {canManage ? (
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => setRenaming(cam)}
                          aria-label={`Rename ${cam.name}`}
                        >
                          Rename
                        </Button>
                      ) : null}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <RenameCameraDialog
        camera={renaming}
        onClose={() => setRenaming(null)}
        onSaved={(saved) => {
          setRenaming(null);
          update(saved);
        }}
      />
    </>
  );
}
