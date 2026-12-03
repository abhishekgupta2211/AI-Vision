"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useEffect, useState } from "react";
import { Button, FormError, TextField } from "@/components/ui";
import { type AdminApiError, type AdminStage, adminApi, toAdminApiError } from "@/lib/admin-api";

function destinationFor(stage: AdminStage): string {
  return stage === "full" ? "/admin" : "/admin/enroll";
}

export function AdminLoginForm() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<AdminApiError | null>(null);

  // Already signed in: go straight on (to the console, or the enrol step for a half-signed-in session).
  useEffect(() => {
    const ctrl = new AbortController();
    adminApi.session({ signal: ctrl.signal, authRedirect: false }).then(
      (session) => router.replace(destinationFor(session.stage)),
      () => undefined,
    );
    return () => ctrl.abort();
  }, [router]);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const result = await adminApi.login({
        email: email.trim(),
        password,
        totp_code: code.trim() || undefined,
      });
      router.replace(destinationFor(result.stage));
    } catch (err) {
      setError(toAdminApiError(err));
      setBusy(false);
    }
  }

  return (
    <>
      <h1 className="text-xl font-semibold text-ink">Platform sign in</h1>
      <p className="mt-1 text-sm text-ink/70">
        For Technobren platform operators. This console is separate from any customer account.
      </p>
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
        <TextField
          label="Authenticator code"
          type="text"
          name="totp_code"
          inputMode="numeric"
          autoComplete="one-time-code"
          maxLength={12}
          value={code}
          onChange={(e) => setCode(e.target.value)}
          hint="Required once two-factor is set up. Leave blank the first time you sign in."
        />
        <FormError error={error} />
        <Button type="submit" loading={busy} className="w-full">
          Sign in
        </Button>
      </form>
    </>
  );
}
