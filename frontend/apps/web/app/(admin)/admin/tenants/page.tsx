import type { Metadata } from "next";
import { AdminTenantsList } from "./tenants-list";

export const metadata: Metadata = { title: "Tenants" };

export default function AdminTenantsPage() {
  return <AdminTenantsList />;
}
