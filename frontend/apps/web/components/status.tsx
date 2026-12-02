import type { EdgeConnection } from "@/lib/types";
import { Badge } from "./ui";

const EDGE: Record<EdgeConnection, { tone: "green" | "gray" | "red"; label: string }> = {
  online: { tone: "green", label: "Online" },
  offline: { tone: "gray", label: "Offline" },
  revoked: { tone: "red", label: "Revoked" },
};

export function EdgeBadge({ connection }: { connection: EdgeConnection }) {
  const s = EDGE[connection] ?? { tone: "gray", label: connection };
  return <Badge tone={s.tone}>{s.label}</Badge>;
}

const CHANNEL: Record<string, { tone: "green" | "gray" | "red" | "amber"; label: string }> = {
  online: { tone: "green", label: "Online" },
  offline: { tone: "gray", label: "Offline" },
  stream_unavailable: { tone: "amber", label: "No stream" },
  auth_failed: { tone: "red", label: "Login failed" },
  unknown: { tone: "gray", label: "Unknown" },
};

export function DeviceStatusBadge({ status }: { status: string }) {
  const s = CHANNEL[status] ?? { tone: "gray", label: status };
  return <Badge tone={s.tone}>{s.label}</Badge>;
}

export function PairingBadge({ status }: { status: string }) {
  return status === "claimed" ? (
    <Badge tone="amber">Waiting for confirmation</Badge>
  ) : (
    <Badge tone="blue">Waiting for the edge</Badge>
  );
}
