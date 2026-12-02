"use client";

import type { ReactNode } from "react";
import { AppShell } from "@/components/app-shell";
import { BrandMark } from "@/components/icons";
import { ReauthProvider } from "@/components/reauth";
import { ErrorState, LoadingState } from "@/components/ui";
import { SessionProvider } from "@/lib/session";

function FullPage({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-4 px-4">
      <BrandMark className="size-10" />
      {children}
    </div>
  );
}

export default function SignedInLayout({ children }: { children: ReactNode }) {
  return (
    <SessionProvider
      renderLoading={() => (
        <FullPage>
          <LoadingState label="Loading your workspace…" />
        </FullPage>
      )}
      renderError={(error, retry) => (
        <FullPage>
          <ErrorState error={error} onRetry={retry} title="Your workspace could not be loaded" />
        </FullPage>
      )}
    >
      <ReauthProvider>
        <AppShell>{children}</AppShell>
      </ReauthProvider>
    </SessionProvider>
  );
}
