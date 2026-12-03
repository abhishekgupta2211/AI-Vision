import type { Metadata } from "next";
import { UsersList } from "./users-list";

export const metadata: Metadata = { title: "Team" };

export default function UsersPage() {
  return <UsersList />;
}
