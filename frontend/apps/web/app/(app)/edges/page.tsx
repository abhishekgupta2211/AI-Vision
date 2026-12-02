import type { Metadata } from "next";
import { EdgesList } from "./edges-list";

export const metadata: Metadata = { title: "Edge devices" };

export default function EdgesPage() {
  return <EdgesList />;
}
