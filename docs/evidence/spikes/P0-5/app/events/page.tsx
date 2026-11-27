type EventRow = { id: string; camera: string; kind: string; at: string };
const rows: EventRow[] = Array.from({ length: 25 }, (_, i) => ({ id: `ev-${i}`, camera: `Channel ${(i % 8) + 1}`, kind: "restricted_zone_intrusion", at: new Date(Date.UTC(2026, 10, 26, 12, i)).toISOString() }));

export default function Events() {
  return (
    <table className="w-full text-sm">
      <thead><tr><th className="text-left">Camera</th><th className="text-left">Event</th><th className="text-left">Time (UTC)</th></tr></thead>
      <tbody>{rows.map((r) => (<tr key={r.id}><td>{r.camera}</td><td>{r.kind}</td><td>{r.at}</td></tr>))}</tbody>
    </table>
  );
}