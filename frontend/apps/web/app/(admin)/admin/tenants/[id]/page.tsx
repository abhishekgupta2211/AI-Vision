import type { Metadata } from "next";
import { AdminTenantDetail } from "./tenant-detail";

export const metadata: Metadata = { title: "Tenant" };

export default async function AdminTenantPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <AdminTenantDetail tenantId={id} />;
}
