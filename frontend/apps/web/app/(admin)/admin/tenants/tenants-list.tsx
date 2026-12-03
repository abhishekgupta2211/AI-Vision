"use client";

import Link from "next/link";
import { Card, EmptyState, ErrorState, LoadingState, PageHeader } from "@/components/ui";
import { adminApi, type TenantListItem } from "@/lib/admin-api";
import { formatDateTime } from "@/lib/format";
import { useApiData } from "@/lib/use-api";
import { ServiceProfileBadge, TenantStatusBadge } from "./tenant-badges";

function counts(t: TenantListItem): string {
  return `${t.counts.sites} sites · ${t.counts.cameras} cameras · ${t.counts.edges} edges · ${t.counts.users} users`;
}

export function AdminTenantsList() {
  const tenants = useApiData("admin-tenants", (s) => adminApi.listTenants(s), { refreshMs: 30000 });
  const items = tenants.data?.items ?? [];

  return (
    <>
      <PageHeader
        title="Tenants"
        description="Customer accounts and their platform-level totals. Open a tenant to suspend or reactivate it. No tenant video or content is shown here."
      />

      <Card padded={false}>
        {tenants.loading ? (
          <LoadingState label="Loading tenants…" />
        ) : tenants.error && !tenants.data ? (
          <ErrorState error={tenants.error} onRetry={tenants.reload} title="Tenants could not be loaded" />
        ) : items.length === 0 ? (
          <EmptyState title="No tenants yet" description="Customer accounts appear here once they are created." />
        ) : (
          <>
            {/* Table on tablets and up */}
            <div className="hidden overflow-x-auto md:block">
              <table className="w-full min-w-[52rem] text-left text-sm">
                <caption className="sr-only">Tenants</caption>
                <thead className="border-b border-line bg-neutral-50 text-xs tracking-wide text-ink/60 uppercase">
                  <tr>
                    <th scope="col" className="px-4 py-2.5 font-medium">
                      Ref
                    </th>
                    <th scope="col" className="px-4 py-2.5 font-medium">
                      Name
                    </th>
                    <th scope="col" className="px-4 py-2.5 font-medium">
                      Country
                    </th>
                    <th scope="col" className="px-4 py-2.5 font-medium">
                      Status
                    </th>
                    <th scope="col" className="px-4 py-2.5 font-medium">
                      Service
                    </th>
                    <th scope="col" className="px-4 py-2.5 font-medium">
                      Counts
                    </th>
                    <th scope="col" className="px-4 py-2.5 font-medium">
                      Created
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {items.map((t) => (
                    <tr key={t.id} className="hover:bg-neutral-50/60">
                      <td className="px-4 py-3 font-mono text-xs text-ink/70">{t.ref}</td>
                      <td className="px-4 py-3">
                        <Link href={`/admin/tenants/${t.id}`} className="font-medium text-brand-700 hover:underline">
                          {t.name}
                        </Link>
                      </td>
                      <td className="px-4 py-3 text-ink/80">{t.country}</td>
                      <td className="px-4 py-3">
                        <TenantStatusBadge status={t.status} />
                      </td>
                      <td className="px-4 py-3">
                        <ServiceProfileBadge profile={t.service_profile} />
                      </td>
                      <td className="px-4 py-3 text-xs text-ink/70">{counts(t)}</td>
                      <td className="px-4 py-3 text-ink/70">{formatDateTime(t.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {/* Cards on phones */}
            <ul className="divide-y divide-line md:hidden">
              {items.map((t) => (
                <li key={t.id}>
                  <Link
                    href={`/admin/tenants/${t.id}`}
                    className="flex flex-col gap-2 px-4 py-3 hover:bg-neutral-50/60"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <p className="truncate font-medium text-ink">{t.name}</p>
                        <p className="font-mono text-xs text-ink/60">{t.ref}</p>
                      </div>
                      <TenantStatusBadge status={t.status} />
                    </div>
                    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-ink/70">
                      <span>{t.country}</span>
                      <ServiceProfileBadge profile={t.service_profile} />
                    </div>
                    <p className="text-xs text-ink/70">{counts(t)}</p>
                    <p className="text-xs text-ink/50">Created {formatDateTime(t.created_at)}</p>
                  </Link>
                </li>
              ))}
            </ul>
          </>
        )}
      </Card>
    </>
  );
}
