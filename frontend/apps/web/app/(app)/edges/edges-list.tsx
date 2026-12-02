"use client";

import Link from "next/link";
import { type FormEvent, useEffect, useState } from "react";
import { isCancelled, useReauth } from "@/components/reauth";
import { EdgeBadge, PairingBadge } from "@/components/status";
import {
  Alert,
  Button,
  Card,
  Dialog,
  EmptyState,
  ErrorState,
  FormError,
  LinkButton,
  LoadingState,
  PageHeader,
  TextField,
} from "@/components/ui";
import { type ApiError, api, toApiError } from "@/lib/api";
import { msUntil } from "@/lib/clock";
import { formatDateTime, formatRelative } from "@/lib/format";
import { useSession } from "@/lib/session";
import type { Edge } from "@/lib/types";
import { useApiData } from "@/lib/use-api";

function RenameEdgeDialog({
  edge,
  onClose,
  onSaved,
}: {
  edge: Edge | null;
  onClose: () => void;
  onSaved: (e: Edge) => void;
}) {
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  useEffect(() => {
    if (edge) {
      setName(edge.name);
      setBusy(false);
      setError(null);
    }
  }, [edge]);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!edge) return;
    setBusy(true);
    setError(null);
    try {
      onSaved(await api.renameEdge(edge.id, name.trim()));
    } catch (err) {
      setError(toApiError(err));
      setBusy(false);
    }
  }

  return (
    <Dialog
      open={edge !== null}
      onClose={onClose}
      busy={busy}
      title="Rename edge device"
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button type="submit" form="rename-edge-form" loading={busy} disabled={!name.trim()}>
            Save
          </Button>
        </>
      }
    >
      <form id="rename-edge-form" className="flex flex-col gap-4" onSubmit={onSubmit}>
        <TextField
          label="Name"
          name="name"
          required
          maxLength={120}
          value={name}
          onChange={(e) => setName(e.target.value)}
          error={error?.fieldError("name")}
        />
        <FormError error={error && error.fieldErrors.length === 0 ? error : null} />
      </form>
    </Dialog>
  );
}

function RevokeEdgeDialog({
  edge,
  onClose,
  onRevoked,
}: {
  edge: Edge | null;
  onClose: () => void;
  onRevoked: (e: Edge) => void;
}) {
  const { withReauth } = useReauth();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  useEffect(() => {
    if (edge) {
      setBusy(false);
      setError(null);
    }
  }, [edge]);

  async function onRevoke() {
    if (!edge) return;
    setBusy(true);
    setError(null);
    try {
      onRevoked(await withReauth(() => api.revokeEdge(edge.id)));
    } catch (err) {
      if (!isCancelled(err)) setError(toApiError(err));
      setBusy(false);
    }
  }

  return (
    <Dialog
      open={edge !== null}
      onClose={onClose}
      busy={busy}
      title={edge ? `Revoke ${edge.name}?` : "Revoke edge device"}
      description="The device loses access at once and stops forwarding video. To use it again, pair it again with a new code."
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button variant="danger" onClick={onRevoke} loading={busy}>
            Revoke device
          </Button>
        </>
      }
    >
      {error ? <FormError error={error} /> : null}
    </Dialog>
  );
}

export function EdgesList() {
  const { can } = useSession();
  const edges = useApiData("edges", (s) => api.listEdges(s), { refreshMs: 15000 });
  const sites = useApiData("sites", (s) => api.listSites(s));
  const pairings = useApiData("pairings", (s) => api.listPairings(s), { refreshMs: 15000 });
  const [renaming, setRenaming] = useState<Edge | null>(null);
  const [revoking, setRevoking] = useState<Edge | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const siteName = new Map((sites.data?.items ?? []).map((s) => [s.id, s.name]));
  const items = edges.data?.items ?? [];
  const pending = (pairings.data?.items ?? []).filter((p) => msUntil(p.expires_at) > 0);
  const canPair = can("edge.pair");
  const canManage = can("edge.manage");
  const canRevoke = can("edge.revoke");

  const replace = (edge: Edge) =>
    edges.mutate((d) => (d ? { items: d.items.map((e) => (e.id === edge.id ? edge : e)) } : d));

  return (
    <>
      <PageHeader
        title="Edge devices"
        description="Windows PCs at your sites that connect recorders to AI Vision. A device shows offline when it has not checked in for about a minute."
        actions={canPair ? <LinkButton href="/edges/pair">Pair an edge</LinkButton> : null}
      />

      {notice ? (
        <Alert tone="success" className="mb-4">
          {notice}
        </Alert>
      ) : null}

      {pending.length > 0 ? (
        <Card title="Pairing in progress" className="mb-6" padded={false}>
          <ul className="divide-y divide-line">
            {pending.map((p) => (
              <li key={p.id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
                <div className="min-w-0">
                  <p className="text-sm font-medium text-ink">
                    {p.device_name ?? "Waiting for an edge device"}{" "}
                    <span className="font-normal text-ink/60">at {siteName.get(p.site_id) ?? "a site"}</span>
                  </p>
                  <p className="text-xs text-ink/60">
                    {p.status === "claimed" && p.device_hostname ? `${p.device_hostname} · ` : ""}
                    Code expires {formatDateTime(p.expires_at)}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <PairingBadge status={p.status} />
                  {canPair ? (
                    <LinkButton href={`/edges/pair?pairing=${encodeURIComponent(p.id)}`} variant="secondary" size="sm">
                      Continue
                    </LinkButton>
                  ) : null}
                </div>
              </li>
            ))}
          </ul>
        </Card>
      ) : null}

      <Card padded={false}>
        {edges.loading ? (
          <LoadingState label="Loading edge devices…" />
        ) : edges.error && !edges.data ? (
          <ErrorState error={edges.error} onRetry={edges.reload} />
        ) : items.length === 0 ? (
          <EmptyState
            title="No edge devices yet"
            description="Install the AI Vision Edge Connector on a Windows PC at the site, then pair it with a one-time code."
            action={canPair ? <LinkButton href="/edges/pair">Pair an edge</LinkButton> : null}
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[44rem] text-left text-sm">
              <caption className="sr-only">Edge devices</caption>
              <thead className="border-b border-line bg-neutral-50 text-xs tracking-wide text-ink/60 uppercase">
                <tr>
                  <th scope="col" className="px-4 py-2.5 font-medium">
                    Name
                  </th>
                  <th scope="col" className="px-4 py-2.5 font-medium">
                    Site
                  </th>
                  <th scope="col" className="px-4 py-2.5 font-medium">
                    Status
                  </th>
                  <th scope="col" className="px-4 py-2.5 font-medium">
                    Host
                  </th>
                  <th scope="col" className="px-4 py-2.5 font-medium">
                    Last seen
                  </th>
                  <th scope="col" className="px-4 py-2.5 text-right font-medium">
                    <span className="sr-only">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {items.map((edge) => (
                  <tr key={edge.id} data-testid="edge-row" className="hover:bg-neutral-50/60">
                    <td className="px-4 py-3 font-medium text-ink">{edge.name}</td>
                    <td className="px-4 py-3">
                      <Link
                        href={`/sites/${edge.site_id}`}
                        className="text-ink/80 hover:text-brand-700 hover:underline"
                      >
                        {siteName.get(edge.site_id) ?? "Site"}
                      </Link>
                    </td>
                    <td className="px-4 py-3">
                      <EdgeBadge connection={edge.connection} />
                    </td>
                    <td className="px-4 py-3 text-ink/80">
                      {edge.hostname || "—"}
                      {edge.version ? <span className="block text-xs text-ink/50">v{edge.version}</span> : null}
                    </td>
                    <td className="px-4 py-3 text-ink/80" title={formatDateTime(edge.last_seen_at)}>
                      {edge.status === "revoked"
                        ? `Revoked ${formatRelative(edge.revoked_at)}`
                        : formatRelative(edge.last_seen_at)}
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex justify-end gap-1">
                        {canManage && edge.status === "active" ? (
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => setRenaming(edge)}
                            aria-label={`Rename ${edge.name}`}
                          >
                            Rename
                          </Button>
                        ) : null}
                        {canRevoke && edge.status === "active" ? (
                          <Button
                            variant="ghost"
                            size="sm"
                            className="text-red-700 hover:bg-red-50"
                            onClick={() => {
                              setNotice(null);
                              setRevoking(edge);
                            }}
                            aria-label={`Revoke ${edge.name}`}
                          >
                            Revoke
                          </Button>
                        ) : null}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <RenameEdgeDialog
        edge={renaming}
        onClose={() => setRenaming(null)}
        onSaved={(edge) => {
          setRenaming(null);
          replace(edge);
          setNotice(`Renamed to ${edge.name}.`);
        }}
      />
      <RevokeEdgeDialog
        edge={revoking}
        onClose={() => setRevoking(null)}
        onRevoked={(edge) => {
          setRevoking(null);
          replace(edge);
          setNotice(`${edge.name} was revoked.`);
        }}
      />
    </>
  );
}
