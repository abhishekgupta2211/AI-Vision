"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { type FormEvent, useEffect, useState } from "react";
import { Button, FormError, TextField } from "@/components/ui";
import { type ApiError, api, safeNext, toApiError } from "@/lib/api";

export function LoginForm() {
  const router = useRouter();
  const params = useSearchParams();
  const next = safeNext(params.get("next"));
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  // Already signed in: go straight on.
  useEffect(() => {
    const ctrl = new AbortController();
    api.session({ signal: ctrl.signal, authRedirect: false }).then(
      () => router.replace(next),
      () => undefined,
    );
    return () => ctrl.abort();
  }, [router, next]);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.login(email.trim(), password);
      router.replace(next);
    } catch (err) {
      setError(toApiError(err));
      setBusy(false);
    }
  }

  return (
    <>
      <h1 className="text-xl font-semibold text-ink">Sign in</h1>
      <p className="mt-1 text-sm text-ink/70">Use the email address and password of your AI Vision account.</p>
      <form className="mt-6 flex flex-col gap-4" onSubmit={onSubmit}>
        <TextField
          label="Email address"
          type="email"
          name="email"
          autoComplete="username"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <TextField
          label="Password"
          type="password"
          name="password"
          autoComplete="current-password"
          required
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        <FormError error={error} />
        <Button type="submit" loading={busy} className="w-full">
          Sign in
        </Button>
      </form>
      <p className="mt-6 text-center text-sm text-ink/70">
        New to AI Vision?{" "}
        <Link href="/register" className="font-medium text-brand-700 hover:underline">
          Register your company
        </Link>
      </p>
    </>
  );
}
