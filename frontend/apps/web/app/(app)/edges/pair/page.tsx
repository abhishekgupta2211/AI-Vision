import type { Metadata } from "next";
import { Suspense } from "react";
import { LoadingState } from "@/components/ui";
import { PairingFlow } from "./pairing-flow";

export const metadata: Metadata = { title: "Pair an edge device" };

export default function PairEdgePage() {
  return (
    <Suspense fallback={<LoadingState />}>
      <PairingFlow />
    </Suspense>
  );
}
