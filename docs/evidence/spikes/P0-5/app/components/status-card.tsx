"use client";
import { useEffect, useState } from "react";

export function StatusCard({ label, endpoint }: { label: string; endpoint: string }) {
  const [state, setState] = useState<"unknown" | "ok" | "down">("unknown");
  useEffect(() => {
    let cancelled = false;
    fetch(endpoint, { cache: "no-store" })
      .then((r) => { if (!cancelled) setState(r.ok ? "ok" : "down"); })
      .catch(() => { if (!cancelled) setState("down"); });
    return () => { cancelled = true; };
  }, [endpoint]);
  return (
    <div className="rounded border p-4">
      <div className="text-sm text-gray-500">{label}</div>
      <div className={state === "ok" ? "text-green-700" : state === "down" ? "text-red-700" : "text-gray-500"}>{state}</div>
    </div>
  );
}