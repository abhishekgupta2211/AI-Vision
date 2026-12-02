import type { Metadata } from "next";
import { Suspense } from "react";
import { LoadingState } from "@/components/ui";
import { CompleteForm } from "./complete-form";

export const metadata: Metadata = { title: "Set your password" };

export default function RegisterCompletePage() {
  return (
    <Suspense fallback={<LoadingState />}>
      <CompleteForm />
    </Suspense>
  );
}
