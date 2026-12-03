"use client";

import type { ReactNode } from "react";
import { Alert, Card, ErrorState, PageHeader, Spinner } from "@/components/ui";
import { adminApi, type AdminOverview as Overview } from "@/lib/admin-api";
import { type ApiData, useApiData } from "@/lib/use-api";

function num(value: number): string {
  return value.toLocaleString("en");
}

function StatCard({
  label,
  state,
  value,
  detail,
}: {
  label: string;
  state: ApiData<Overview>;
  value: (data: Overview) => ReactNode;
  detail?: (data: Overview) => ReactNode;
}) {
  return (
    <div className="flex flex-col gap-3 rounded-lg border border-line bg-white p-4 shadow-xs">
      <span className="text-sm font-medium text-ink/70">{label}</span>
      <div className="min-h-9" aria-live="polite">
        {state.data !== undefined ? (
          <>
            <p className="text-3xl font-semibold tracking-tight text-ink">{value(state.data)}</p>
            {detail ? <p className="mt-1 text-xs text-ink/60">{detail(state.data)}</p> : null}
          </>
        ) : state.error ? (
          <p className="text-sm text-red-700">Could not load ({state.error.code})</p>
        ) : (
          <Spinner className="size-5 text-ink/40" />
        )}
      </div>
    </div>
  );
}

export function AdminOverview() {
  const overview = useApiData("admin-overview", (s) => adminApi.overview(s), { refreshMs: 30000 });

  return (
    <>
      <PageHeader
        title="Platform overview"
        description="Aggregate counts across every tenant. This console shows account and usage totals only — never tenant cameras, live video, events or snapshots."
      />

      {overview.error && !overview.data ? (
        <Card>
          <ErrorState error={overview.error} onRetry={overview.reload} title="The overview could not be loaded" />
        </Card>
      ) : (
        <section aria-label="Platform totals" className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <StatCard
            label="Tenants"
            state={overview}
            value={(d) => num(d.tenants.total)}
            detail={(d) =>
              `${num(d.tenants.active)} active · ${num(d.tenants.suspended)} suspended · ${num(d.tenants.closing_closed)} closing/closed`
            }
          />
          <StatCard label="Sites" state={overview} value={(d) => num(d.sites)} />
          <StatCard label="Cameras" state={overview} value={(d) => num(d.cameras)} />
          <StatCard
            label="Edge devices online"
            state={overview}
            value={(d) => (
              <span>
                {num(d.edges.online)}
                <span className="text-lg font-medium text-ink/50"> / {num(d.edges.total)}</span>
              </span>
            )}
            detail={() => "online / total paired"}
          />
          <StatCard label="Users" state={overview} value={(d) => num(d.users)} detail={() => "across all tenants"} />
          <StatCard
            label="Events (24h)"
            state={overview}
            value={(d) => num(d.events_24h)}
            detail={() => "count only — no event content"}
          />
          <StatCard
            label="Snapshots stored"
            state={overview}
            value={(d) => num(d.snapshots)}
            detail={() => "count only — no images"}
          />
        </section>
      )}

      <Alert tone="info" className="mt-6">
        The platform console never opens a tenant's cameras, live view, events or recordings. It shows only
        platform-level totals and the allowlisted tenant account fields.
      </Alert>
    </>
  );
}
