import type { ReactNode } from "react";
import "./globals.css";

export const metadata = { title: "Technobren AI Vision (P0-5 spike)" };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-white antialiased">
        <header className="border-b px-6 py-3 font-semibold text-[--brand-600]">Technobren AI Vision</header>
        <main className="mx-auto max-w-5xl p-6">{children}</main>
      </body>
    </html>
  );
}