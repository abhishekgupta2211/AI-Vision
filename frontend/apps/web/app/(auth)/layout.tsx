import type { ReactNode } from "react";
import { BrandMark } from "@/components/icons";

export default function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col">
      <header className="flex items-center gap-3 px-4 py-5 sm:px-8">
        <BrandMark className="size-8" />
        <span className="text-base font-semibold text-ink">
          Technobren <span className="text-brand-600">AI Vision</span>
        </span>
      </header>
      <main className="flex flex-1 items-start justify-center px-4 pt-4 pb-16 sm:items-center sm:pt-0">
        <div className="w-full max-w-md rounded-xl border border-line bg-white p-6 shadow-sm sm:p-8">{children}</div>
      </main>
      <footer className="px-4 pb-6 text-center text-xs text-ink/50">
        Your recorder keeps recording locally. AI Vision adds live view and analytics.
      </footer>
    </div>
  );
}
