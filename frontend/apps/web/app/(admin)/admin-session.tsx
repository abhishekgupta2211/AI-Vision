"use client";

import { createContext, useContext } from "react";
import type { AdminSession } from "@/lib/admin-api";

export interface AdminSessionValue {
  session: AdminSession;
  /** Re-reads GET /admin-api/auth/session into the context. */
  refresh: () => Promise<void>;
  /** Ends the admin session and goes to /admin/login. */
  signOut: () => Promise<void>;
}

export const AdminSessionContext = createContext<AdminSessionValue | null>(null);

export function useAdminSession(): AdminSessionValue {
  const value = useContext(AdminSessionContext);
  if (!value) throw new Error("useAdminSession must be used inside the admin layout");
  return value;
}
