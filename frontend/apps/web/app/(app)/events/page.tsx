import type { Metadata } from "next";
import { Suspense } from "react";
import { LoadingState } from "@/components/ui";
import { EventsList } from "./events-list";

export const metadata: Metadata = { title: "Events" };

export default function EventsPage() {
  return (
    <Suspense fallback={<LoadingState label="Loading events…" />}>
      <EventsList />
    </Suspense>
  );
}
