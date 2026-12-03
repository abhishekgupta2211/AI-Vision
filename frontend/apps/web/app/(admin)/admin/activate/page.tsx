import type { Metadata } from "next";
import { Suspense } from "react";
import { AdminAuthShell, AdminLoading } from "../../admin-shell";
import { AdminActivateForm } from "./activate-form";

export const metadata: Metadata = { title: "Activate your admin account" };

export default function AdminActivatePage() {
  return (
    <AdminAuthShell>
      <Suspense fallback={<AdminLoading label="Loading…" />}>
        <AdminActivateForm />
      </Suspense>
    </AdminAuthShell>
  );
}
