"use client";

import Link from "next/link";
import { eventLabel, formatConfidence } from "@/lib/events";
import { formatDateTime, formatRelative } from "@/lib/format";
import type { AiEvent } from "@/lib/types";
import { EventStatusBadge, SeverityBadge } from "./status";

const CELL = "md:px-4 md:py-3";

/** A table on wider screens; on phones every row is shown as a card. The whole row links to the event. */
export function EventsTable({ items, caption = "Events" }: { items: readonly AiEvent[]; caption?: string }) {
  return (
    <table className="block w-full text-left text-sm md:table">
      <caption className="sr-only">{caption}</caption>
      <thead className="hidden border-b border-line bg-neutral-50 text-xs tracking-wide text-ink/60 uppercase md:table-header-group">
        <tr>
          <th scope="col" className="px-4 py-2.5 font-medium">
            Time
          </th>
          <th scope="col" className="px-4 py-2.5 font-medium">
            Camera
          </th>
          <th scope="col" className="px-4 py-2.5 font-medium">
            Event
          </th>
          <th scope="col" className="px-4 py-2.5 font-medium">
            Severity
          </th>
          <th scope="col" className="px-4 py-2.5 font-medium">
            Status
          </th>
          <th scope="col" className="px-4 py-2.5 text-right font-medium">
            Confidence
          </th>
        </tr>
      </thead>
      <tbody className="block divide-y divide-line md:table-row-group">
        {items.map((e) => (
          <tr
            key={e.id}
            data-testid="event-row"
            data-event-id={e.id}
            className="relative grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1 px-4 py-3 hover:bg-neutral-50/60 md:table-row md:p-0"
          >
            <td className={`row-start-3 text-xs text-ink/60 md:text-sm md:text-ink/80 ${CELL}`}>
              <time dateTime={e.occurred_at} title={formatDateTime(e.occurred_at)}>
                <span className="md:hidden">{formatRelative(e.occurred_at)}</span>
                <span className="hidden md:inline">{formatDateTime(e.occurred_at)}</span>
              </time>
              <span className="hidden text-xs text-ink/50 md:block">{formatRelative(e.occurred_at)}</span>
            </td>
            <td className={`row-start-2 truncate text-ink/80 ${CELL}`}>{e.camera_name}</td>
            <td className={`row-start-1 min-w-0 ${CELL}`}>
              <Link
                href={`/events/${e.id}`}
                className="font-medium text-ink after:absolute after:inset-0 hover:text-brand-700 hover:underline"
              >
                {eventLabel(e.type)}
              </Link>
            </td>
            <td className={`col-start-2 row-start-2 justify-self-end md:justify-self-auto ${CELL}`}>
              <SeverityBadge severity={e.severity} />
            </td>
            <td className={`col-start-2 row-start-1 justify-self-end md:justify-self-auto ${CELL}`}>
              <EventStatusBadge status={e.status} />
            </td>
            <td
              className={`col-start-2 row-start-3 justify-self-end text-xs text-ink/70 tabular-nums md:text-right md:text-sm ${CELL}`}
            >
              <span className="md:hidden">Confidence </span>
              {formatConfidence(e.peak_confidence)}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
