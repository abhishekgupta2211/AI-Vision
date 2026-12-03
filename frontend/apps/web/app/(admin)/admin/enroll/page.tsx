import type { Metadata } from "next";
import { AdminEnrollForm } from "./enroll-form";

export const metadata: Metadata = { title: "Set up two-factor" };

export default function AdminEnrollPage() {
  return <AdminEnrollForm />;
}
