"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import { CamerasIcon, EdgesIcon, EventsIcon, SitesIcon } from "@/components/icons";
import { Card, cx, ErrorState, LinkButton, PageHeader, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { useSession } from "@/lib/session";
import { type ApiData, useApiData } from "@/lib/use-api";

function StatCard<T>({
  label,
  href,
  icon,
  state,
  value,
  detail,
}: {
  label: string;
  href: string;
  icon: ReactNode;
  state: ApiData<T>;
  value: (data: T) => ReactNode;
  detail?: (data: T) => ReactNode;
}) {
  return (
    <Link
      href={href}
      className="group flex flex-col gap-3 rounded-lg border border-line bg-white p-4 shadow-xs transition-colors hover:border-brand-200"
    >
      <div className="flex items-center justify-between">
        <span className="text-sm font-medium text-ink/70">{label}</span>
        <span className="text-ink/40 group-hover:text-brand-600">{icon}</span>
      </div>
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
    </Link>
  );
}

/** The open-events count reads one page of the list; at this size it is shown as "200+". */
const OPEN_EVENTS_CAP = 200;

export function Dashboard() {
  const { session, can } = useSession();
  const canEdges = can("edge.read");
  const canCameras = can("camera.read");
  const sites = useApiData("sites", (s) => api.listSites(s), { refreshMs: 30000 });
  const edges = useApiData(canEdges ? "edges" : null, (s) => api.listEdges(s), { refreshMs: 15000 });
  const cameras = useApiData(canCameras ? "cameras" : null, (s) => api.listCameras(s), { refreshMs: 30000 });
  const canEvents = can("event.read");
  const openEvents = useApiData(
    canEvents ? "events:open" : null,
    (s) => api.listEvents({ status: "open", limit: OPEN_EVENTS_CAP }, s),
    { refreshMs: 15000 },
  );
  const statCount = 1 + (canEdges ? 1 : 0) + (canCameras ? 2 : 0) + (canEvents ? 1 : 0);

  const siteCount = sites.data?.items.length ?? 0;
  const activeEdges = edges.data?.items.filter((e) => e.status === "active") ?? [];
  const cameraCount = cameras.data?.items.length ?? 0;

  const steps = [
    { done: siteCount > 0, label: "Add your first site", href: "/sites", allowed: can("site.create") },
    {
      done: activeEdges.length > 0,
      label: "Pair an edge device at the site",
      href: "/edges/pair",
      allowed: can("edge.pair"),
    },
    {
      done: cameraCount > 0,
      label: "Let the edge report its recorder and cameras",
      href: "/cameras",
      allowed: canCameras,
    },
  ];
  const setupDone = steps.every((s) => s.done);
  const firstName = session.user.display_name.split(/\s+/)[0] || session.user.display_name;

  return (
    <>
      <PageHeader title={`Welcome, ${firstName}`} description={`Overview of ${session.tenant.name}.`} />

      {sites.error && !sites.data ? (
        <Card className="mb-6">
          <ErrorState error={sites.error} onRetry={sites.reload} />
        </Card>
      ) : null}

      <section
        aria-label="Summary"
        className={cx(
          "grid grid-cols-1 gap-4 sm:grid-cols-2",
          statCount > 4 ? "lg:grid-cols-3 2xl:grid-cols-5" : "xl:grid-cols-4",
        )}
      >
        <StatCard
          label="Sites"
          href="/sites"
          icon={<SitesIcon />}
          state={sites}
          value={(d) => d.items.length}
          detail={(d) => (d.items.length === 1 ? "1 location" : `${d.items.length} locations`)}
        />
        {canEdges ? (
          <StatCard
            label="Edge devices online"
            href="/edges"
            icon={<EdgesIcon />}
            state={edges}
            value={(d) => {
              const active = d.items.filter((e) => e.status === "active");
              return (
                <span data-testid="edges-online">
                  {active.filter((e) => e.connection === "online").length}
                  <span className="text-lg font-medium text-ink/50"> / {active.length}</span>
                </span>
              );
            }}
            detail={(d) => {
              const revoked = d.items.filter((e) => e.status === "revoked").length;
              return revoked ? `${revoked} revoked` : "online / paired";
            }}
          />
        ) : null}
        {canCameras ? (
          <StatCard
            label="Cameras"
            href="/cameras"
            icon={<CamerasIcon />}
            state={cameras}
            value={(d) => d.items.length}
            detail={(d) => `${d.items.filter((c) => c.status === "online").length} online`}
          />
        ) : null}
        {canCameras ? (
          <StatCard
            label="Forwarding to the cloud"
            href="/cameras"
            icon={<CamerasIcon />}
            state={cameras}
            value={(d) => d.items.filter((c) => c.forwarding_enabled).length}
            detail={() => "cameras with live view and AI enabled"}
          />
        ) : null}
        {canEvents ? (
          <StatCard
            label="Open events"
            href="/events?status=open"
            icon={<EventsIcon />}
            state={openEvents}
            value={(d) => (
              <span data-testid="open-events">
                {d.items.length >= OPEN_EVENTS_CAP ? `${OPEN_EVENTS_CAP}+` : d.items.length}
              </span>
            )}
            detail={(d) => (d.items.length === 0 ? "nothing waiting" : "waiting to be acknowledged")}
          />
        ) : null}
      </section>

      {sites.data && !setupDone ? (
        <Card title="Get started" className="mt-6">
          <ol className="flex flex-col gap-3">
            {steps.map((step, i) => (
              <li key={step.label} className="flex items-center gap-3">
                <span
                  className={cx(
                    "flex size-7 shrink-0 items-center justify-center rounded-full text-xs font-semibold",
                    step.done ? "bg-emerald-100 text-emerald-800" : "bg-neutral-100 text-ink/70",
                  )}
                  aria-hidden="true"
                >
                  {step.done ? "✓" : i + 1}
                </span>
                <span className={cx("flex-1 text-sm", step.done ? "text-ink/50 line-through" : "text-ink")}>
                  {step.label}
                  <span className="sr-only">{step.done ? " (done)" : ""}</span>
                </span>
                {!step.done && step.allowed ? (
                  <LinkButton href={step.href} variant="secondary" size="sm">
                    Start
                  </LinkButton>
                ) : null}
              </li>
            ))}
          </ol>
        </Card>
      ) : null}
    </>
  );
}
