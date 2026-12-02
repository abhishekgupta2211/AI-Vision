"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { DeleteSiteDialog, SiteFormDialog } from "@/components/site-dialogs";
import { DeviceStatusBadge, EdgeBadge, PairingBadge } from "@/components/status";
import {
  Button,
  Card,
  DescriptionList,
  EmptyState,
  ErrorState,
  LinkButton,
  LoadingState,
  PageHeader,
} from "@/components/ui";
import { api } from "@/lib/api";
import { msUntil } from "@/lib/clock";
import { countryName } from "@/lib/countries";
import { formatDateTime, formatRelative, formatResolution } from "@/lib/format";
import { useSession } from "@/lib/session";
import { useApiData } from "@/lib/use-api";

export function SiteDetail({ siteId }: { siteId: string }) {
  const router = useRouter();
  const { can } = useSession();
  const site = useApiData(`site:${siteId}`, (s) => api.getSite(siteId, s));
  const canEdges = can("edge.read");
  const canCameras = can("camera.read");
  const edges = useApiData(canEdges ? "edges" : null, (s) => api.listEdges(s), { refreshMs: 15000 });
  const pairings = useApiData(canEdges ? "pairings" : null, (s) => api.listPairings(s), { refreshMs: 15000 });
  const cameras = useApiData(canCameras ? "cameras" : null, (s) => api.listCameras(s), { refreshMs: 30000 });
  const [editing, setEditing] = useState(false);
  const [deleting, setDeleting] = useState(false);

  if (site.loading) return <LoadingState label="Loading site…" />;
  if (site.error && !site.data) {
    if (site.error.status === 404) {
      return (
        <Card>
          <EmptyState
            title="Site not found"
            description="This site does not exist or you do not have access to it."
            action={<LinkButton href="/sites">Back to sites</LinkButton>}
          />
        </Card>
      );
    }
    return (
      <Card>
        <ErrorState error={site.error} onRetry={site.reload} />
      </Card>
    );
  }
  const s = site.data;
  if (!s) return null;

  const siteEdges = (edges.data?.items ?? []).filter((e) => e.site_id === s.id);
  const sitePairings = (pairings.data?.items ?? []).filter((p) => p.site_id === s.id && msUntil(p.expires_at) > 0);
  const siteCameras = (cameras.data?.items ?? []).filter((c) => c.site_id === s.id);

  return (
    <>
      <PageHeader
        back={{ href: "/sites", label: "Sites" }}
        title={s.name}
        description={`${countryName(s.country)} · ${s.timezone.replaceAll("_", " ")}`}
        actions={
          <>
            {can("edge.pair") ? (
              <LinkButton href={`/edges/pair?site=${encodeURIComponent(s.id)}`}>Pair an edge</LinkButton>
            ) : null}
            {can("site.update") ? (
              <Button variant="secondary" onClick={() => setEditing(true)}>
                Edit
              </Button>
            ) : null}
            {can("site.delete") ? (
              <Button variant="secondary" className="text-red-700" onClick={() => setDeleting(true)}>
                Delete
              </Button>
            ) : null}
          </>
        }
      />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card title="Details" className="lg:col-span-1">
          <DescriptionList
            items={[
              { label: "Country", value: countryName(s.country) },
              { label: "Time zone", value: s.timezone },
              { label: "Address", value: s.address || "—" },
              { label: "Created", value: formatDateTime(s.created_at) },
            ]}
          />
        </Card>

        <div className="flex flex-col gap-6 lg:col-span-2">
          {canEdges ? (
            <Card
              title="Edge devices"
              padded={false}
              actions={
                <Link href="/edges" className="text-sm font-medium text-brand-700 hover:underline">
                  All edge devices
                </Link>
              }
            >
              {edges.loading ? (
                <LoadingState />
              ) : edges.error && !edges.data ? (
                <ErrorState error={edges.error} onRetry={edges.reload} />
              ) : siteEdges.length === 0 && sitePairings.length === 0 ? (
                <EmptyState
                  title="No edge device at this site"
                  description="An edge device is a Windows PC on the site network. It connects your recorder to AI Vision."
                  action={
                    can("edge.pair") ? (
                      <LinkButton href={`/edges/pair?site=${encodeURIComponent(s.id)}`} variant="secondary">
                        Pair an edge
                      </LinkButton>
                    ) : null
                  }
                />
              ) : (
                <ul className="divide-y divide-line">
                  {sitePairings.map((p) => (
                    <li key={p.id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
                      <div className="min-w-0">
                        <p className="text-sm font-medium text-ink">{p.device_name ?? "Pairing in progress"}</p>
                        <p className="text-xs text-ink/60">Code expires {formatDateTime(p.expires_at)}</p>
                      </div>
                      <div className="flex items-center gap-2">
                        <PairingBadge status={p.status} />
                        {can("edge.pair") ? (
                          <LinkButton
                            href={`/edges/pair?pairing=${encodeURIComponent(p.id)}`}
                            variant="secondary"
                            size="sm"
                          >
                            Continue
                          </LinkButton>
                        ) : null}
                      </div>
                    </li>
                  ))}
                  {siteEdges.map((e) => (
                    <li key={e.id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
                      <div className="min-w-0">
                        <p className="text-sm font-medium text-ink">{e.name}</p>
                        <p className="text-xs text-ink/60">
                          {e.hostname || "unknown host"} · last seen {formatRelative(e.last_seen_at)}
                        </p>
                      </div>
                      <EdgeBadge connection={e.connection} />
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          ) : null}

          {canCameras ? (
            <Card title="Cameras" padded={false}>
              {cameras.loading ? (
                <LoadingState />
              ) : cameras.error && !cameras.data ? (
                <ErrorState error={cameras.error} onRetry={cameras.reload} />
              ) : siteCameras.length === 0 ? (
                <EmptyState
                  title="No cameras yet"
                  description="Cameras appear here when the edge device reports the recorder channels at this site."
                />
              ) : (
                <ul className="divide-y divide-line">
                  {siteCameras.map((c) => (
                    <li key={c.id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
                      <div className="min-w-0">
                        <Link
                          href={`/cameras/${c.id}`}
                          className="text-sm font-medium text-ink hover:text-brand-700 hover:underline"
                        >
                          {c.name}
                        </Link>
                        <p className="text-xs text-ink/60">
                          {c.recorder_name} · channel {c.channel_key} · {formatResolution(c)}
                        </p>
                      </div>
                      <div className="flex items-center gap-2">
                        {c.forwarding_enabled ? <span className="text-xs text-ink/60">Forwarding</span> : null}
                        <DeviceStatusBadge status={c.status} />
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          ) : null}
        </div>
      </div>

      <SiteFormDialog
        open={editing}
        site={s}
        onClose={() => setEditing(false)}
        onSaved={(saved) => {
          setEditing(false);
          site.mutate(() => saved);
        }}
      />
      <DeleteSiteDialog
        site={deleting ? s : null}
        onClose={() => setDeleting(false)}
        onDeleted={() => router.push("/sites")}
      />
    </>
  );
}
