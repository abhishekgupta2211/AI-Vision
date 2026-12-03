import type { Metadata } from "next";
import { Suspense } from "react";
import { AdminAuthShell, AdminLoading } from "../../admin-shell";
import { AdminLoginForm } from "./login-form";

export const metadata: Metadata = { title: "Super Admin sign in" };

export default function AdminLoginPage() {
  return (
    <AdminAuthShell>
      <Suspense fallback={<AdminLoading label="Loading…" />}>
        <AdminLoginForm />
      </Suspense>
    </AdminAuthShell>
  );
}
