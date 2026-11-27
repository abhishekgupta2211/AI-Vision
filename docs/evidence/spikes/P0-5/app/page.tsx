import { StatusCard } from "./components/status-card";

export default function Home() {
  return (
    <section className="grid gap-4 sm:grid-cols-3">
      <StatusCard label="API" endpoint="/api-health" />
      <StatusCard label="Media" endpoint="/media-health" />
      <StatusCard label="AI" endpoint="/ai-health" />
    </section>
  );
}