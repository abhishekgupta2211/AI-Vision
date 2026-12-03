"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { type FormEvent, useState } from "react";
import { Alert, Button, cx, FormError, TextField } from "@/components/ui";
import { type AdminApiError, adminApi, toAdminApiError } from "@/lib/admin-api";

const MIN_LENGTH = 12;

/** Mirrors the server password rules (12+ characters, at least 4 different characters). */
function passwordChecks(password: string): { label: string; ok: boolean }[] {
  return [
    { label: `At least ${MIN_LENGTH} characters`, ok: password.length >= MIN_LENGTH },
    { label: "At least 4 different characters", ok: new Set(password).size >= 4 },
  ];
}

export function AdminActivateForm() {
  const router = useRouter();
  const token = useSearchParams().get("token") ?? "";
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<AdminApiError | null>(null);

  const checks = passwordChecks(password);
  const meetsRules = checks.every((c) => c.ok);
  const mismatch = confirm.length > 0 && confirm !== password;
  const linkDead = error?.code === "token_invalid" || error?.code === "already_used";

  if (token.length < 16) {
    return (
      <>
        <h1 className="text-xl font-semibold text-ink">This link is not complete</h1>
        <p className="mt-2 text-sm text-ink/70">
          Open the activation link from your invitation email again, or ask another operator to resend it.
        </p>
        <Link href="/admin/login" className="mt-6 inline-block text-sm font-medium text-brand-700 hover:underline">
          Go to platform sign in
        </Link>
      </>
    );
  }

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!meetsRules || mismatch || !name.trim()) return;
    setBusy(true);
    setError(null);
    try {
      await adminApi.activate({ token, password, display_name: name.trim() });
      router.replace("/admin/enroll");
    } catch (err) {
      setError(toAdminApiError(err));
      setBusy(false);
    }
  }

  return (
    <>
      <h1 className="text-xl font-semibold text-ink">Activate your admin account</h1>
      <p className="mt-1 text-sm text-ink/70">Choose your name and a password. Next you will set up two-factor.</p>
      {linkDead ? (
        <Alert tone="error" className="mt-6" title={error?.userMessage}>
          {error?.code === "already_used" ? (
            <Link href="/admin/login" className="font-medium underline">
              Sign in instead
            </Link>
          ) : (
            <span>Ask another operator to send you a new activation link.</span>
          )}
        </Alert>
      ) : null}
      <form className="mt-6 flex flex-col gap-4" onSubmit={onSubmit}>
        <TextField
          label="Your name"
          name="display_name"
          autoComplete="name"
          required
          maxLength={120}
          value={name}
          onChange={(e) => setName(e.target.value)}
          error={error?.fieldError("display_name")}
        />
        <div className="flex flex-col gap-2">
          <TextField
            label="Password"
            type="password"
            name="password"
            autoComplete="new-password"
            required
            minLength={MIN_LENGTH}
            maxLength={256}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            error={error?.fieldError("password")}
            aria-describedby="admin-password-rules"
          />
          <ul id="admin-password-rules" className="grid gap-1 text-xs">
            {checks.map((c) => (
              <li key={c.label} className={cx("flex items-center gap-1.5", c.ok ? "text-emerald-700" : "text-ink/60")}>
                <span aria-hidden="true">{c.ok ? "✓" : "○"}</span>
                <span>
                  {c.label}
                  <span className="sr-only">{c.ok ? ": done" : ": not yet"}</span>
                </span>
              </li>
            ))}
          </ul>
        </div>
        <TextField
          label="Confirm password"
          type="password"
          name="password_confirm"
          autoComplete="new-password"
          required
          value={confirm}
          onChange={(e) => setConfirm(e.target.value)}
          error={mismatch ? "The passwords do not match." : undefined}
        />
        <FormError error={error && !linkDead && error.fieldErrors.length === 0 ? error : null} />
        <Button
          type="submit"
          loading={busy}
          disabled={!meetsRules || mismatch || !confirm || !name.trim()}
          className="w-full"
        >
          Activate account
        </Button>
      </form>
    </>
  );
}
