import Link from "next/link";
import { BrandMark } from "@/components/icons";

export default function NotFound() {
  return (
    <main className="flex min-h-screen flex-col items-center justify-center gap-4 px-4 text-center">
      <BrandMark className="size-10" />
      <h1 className="text-2xl font-semibold text-ink">Page not found</h1>
      <p className="max-w-sm text-sm text-ink/70">
        The page you asked for does not exist or you do not have access to it.
      </p>
      <Link href="/dashboard" className="text-sm font-medium text-brand-700 hover:underline">
        Go to the dashboard
      </Link>
    </main>
  );
}
