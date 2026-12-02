"use client";

import Link from "next/link";
import { useState } from "react";
import { DeleteSiteDialog, SiteFormDialog } from "@/components/site-dialogs";
import { Alert, Button, Card, EmptyState, ErrorState, LoadingState, PageHeader } from "@/components/ui";
import { api } from "@/lib/api";
import { countryName } from "@/lib/countries";
import { useSession } from "@/lib/session";
import type { Site, SiteListItem } from "@/lib/types";
import { useApiData } from "@/lib/use-api";

export function SitesList() {
  const { session, can } = useSession();
  const sites = useApiData("sites", (s) => api.listSites(s));
  const [creating, setCreating] = useState(false);
  const [editing, setEditing] = useState<Site | null>(null);
  const [deleting, setDeleting] = useState<Site | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const company = useApiData(can("company.read") ? "company" : null, (s) => api.company(s));

  const items: SiteListItem[] = sites.data?.items ?? [];
  const canCreate = can("site.create");
  const canUpdate = can("site.update");
  const canDelete = can("site.delete");

  return (
    <>
      <PageHeader
        title="Sites"
        description={`Locations of ${session.tenant.name}. Each site has its own edge devices, recorders and cameras.`}
        actions={
          canCreate ? (
            <Button
              onClick={() => {
                setNotice(null);
                setCreating(true);
              }}
            >
              Add site
            </Button>
          ) : null
        }
      />

      {notice ? (
        <Alert tone="success" className="mb-4">
          {notice}
        </Alert>
      ) : null}

      <Card padded={false}>
        {sites.loading ? (
          <LoadingState label="Loading sites…" />
        ) : sites.error && !sites.data ? (
          <ErrorState error={sites.error} onRetry={sites.reload} />
        ) : items.length === 0 ? (
          <EmptyState
            title="No sites yet"
            description={
              canCreate
                ? "Add a site for each location with a recorder. Then pair an edge device there."
                : "Your administrator has not added a site you can see."
            }
            action={canCreate ? <Button onClick={() => setCreating(true)}>Add your first site</Button> : null}
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[40rem] text-left text-sm">
              <caption className="sr-only">Sites</caption>
              <thead className="border-b border-line bg-neutral-50 text-xs tracking-wide text-ink/60 uppercase">
                <tr>
                  <th scope="col" className="px-4 py-2.5 font-medium">
                    Name
                  </th>
                  <th scope="col" className="px-4 py-2.5 font-medium">
                    Country
                  </th>
                  <th scope="col" className="px-4 py-2.5 font-medium">
                    Time zone
                  </th>
                  <th scope="col" className="px-4 py-2.5 text-right font-medium">
                    Edges
                  </th>
                  <th scope="col" className="px-4 py-2.5 text-right font-medium">
                    Cameras
                  </th>
                  <th scope="col" className="px-4 py-2.5 text-right font-medium">
                    <span className="sr-only">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {items.map((site) => (
                  <tr key={site.id} className="hover:bg-neutral-50/60" data-testid="site-row">
                    <td className="px-4 py-3">
                      <Link
                        href={`/sites/${site.id}`}
                        className="font-medium text-ink hover:text-brand-700 hover:underline"
                      >
                        {site.name}
                      </Link>
                      {site.address ? <p className="max-w-xs truncate text-xs text-ink/60">{site.address}</p> : null}
                    </td>
                    <td className="px-4 py-3 text-ink/80">{countryName(site.country)}</td>
                    <td className="px-4 py-3 text-ink/80">{site.timezone.replaceAll("_", " ")}</td>
                    <td className="px-4 py-3 text-right tabular-nums">{site.edge_count}</td>
                    <td className="px-4 py-3 text-right tabular-nums">{site.camera_count}</td>
                    <td className="px-4 py-3">
                      <div className="flex justify-end gap-1">
                        {canUpdate ? (
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => setEditing(site)}
                            aria-label={`Edit ${site.name}`}
                          >
                            Edit
                          </Button>
                        ) : null}
                        {canDelete ? (
                          <Button
                            variant="ghost"
                            size="sm"
                            className="text-red-700 hover:bg-red-50"
                            onClick={() => {
                              setNotice(null);
                              setDeleting(site);
                            }}
                            aria-label={`Delete ${site.name}`}
                          >
                            Delete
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

      <SiteFormDialog
        open={creating}
        defaultCountry={company.data?.tenant.country}
        onClose={() => setCreating(false)}
        onSaved={(site) => {
          setCreating(false);
          setNotice(`Site ${site.name} added.`);
          sites.reload();
        }}
      />
      <SiteFormDialog
        open={editing !== null}
        site={editing ?? undefined}
        onClose={() => setEditing(null)}
        onSaved={(site) => {
          setEditing(null);
          setNotice(`Site ${site.name} saved.`);
          sites.reload();
        }}
      />
      <DeleteSiteDialog
        site={deleting}
        onClose={() => setDeleting(null)}
        onDeleted={(site) => {
          setDeleting(null);
          setNotice(`Site ${site.name} deleted.`);
          sites.reload();
        }}
      />
    </>
  );
}
