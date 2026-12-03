"use client";

import { Badge } from "@/components/ui";
import type { ServiceProfile, TenantStatus } from "@/lib/admin-api";

const STATUS_TONE: Record<TenantStatus, "green" | "red" | "amber" | "gray"> = {
  active: "green",
  suspended: "red",
  closing: "amber",
  closed: "gray",
};

const STATUS_LABEL: Record<TenantStatus, string> = {
  active: "Active",
  suspended: "Suspended",
  closing: "Closing",
  closed: "Closed",
};

const PROFILE_TONE: Record<ServiceProfile, "green" | "amber" | "red"> = {
  full: "green",
  read_only: "amber",
  blocked: "red",
};

const PROFILE_LABEL: Record<ServiceProfile, string> = {
  full: "Full service",
  read_only: "Read only",
  blocked: "Blocked",
};

export function statusLabel(status: TenantStatus): string {
  return STATUS_LABEL[status] ?? status;
}

export function profileLabel(profile: ServiceProfile): string {
  return PROFILE_LABEL[profile] ?? profile;
}

export function TenantStatusBadge({ status }: { status: TenantStatus }) {
  return <Badge tone={STATUS_TONE[status] ?? "gray"}>{statusLabel(status)}</Badge>;
}

export function ServiceProfileBadge({ profile }: { profile: ServiceProfile }) {
  return (
    <Badge tone={PROFILE_TONE[profile] ?? "gray"} dot={false}>
      {profileLabel(profile)}
    </Badge>
  );
}
