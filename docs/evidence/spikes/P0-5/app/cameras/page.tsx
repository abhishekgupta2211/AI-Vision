const cameras = Array.from({ length: 16 }, (_, i) => ({ id: `cam-${i + 1}`, name: `Channel ${i + 1}`, state: i % 5 === 0 ? "offline" : "live" }));

export default function Cameras() {
  return (
    <ul className="grid grid-cols-2 gap-3 md:grid-cols-4">
      {cameras.map((c) => (
        <li key={c.id} className="rounded border p-3">
          <div className="font-medium">{c.name}</div>
          <div className={c.state === "live" ? "text-green-700" : "text-red-700"}>{c.state}</div>
        </li>
      ))}
    </ul>
  );
}