"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";
import { Alert, Button, ErrorState, FormError, LoadingState, TextField } from "@/components/ui";
import { type AdminApiError, adminApi, toAdminApiError } from "@/lib/admin-api";
import { useApiData } from "@/lib/use-api";
import { useAdminSession } from "../../admin-session";
import { AdminAuthShell } from "../../admin-shell";

/** A read-only field the operator copies into their authenticator app. */
function CopyField({ label, value, hint }: { label: string; value: string; hint?: string }) {
  const [copied, setCopied] = useState(false);
  async function copy() {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      // clipboard unavailable: the operator can still select the text
    }
  }
  return (
    <div className="flex flex-col gap-1.5">
      <span className="text-sm font-medium text-ink">{label}</span>
      <div className="flex items-stretch gap-2">
        <code className="min-w-0 flex-1 overflow-x-auto rounded-md border border-line bg-neutral-50 px-3 py-2 font-mono text-xs break-all text-ink">
          {value}
        </code>
        <Button type="button" variant="secondary" size="sm" onClick={copy}>
          {copied ? "Copied" : "Copy"}
        </Button>
      </div>
      {hint ? <p className="text-xs text-ink/60">{hint}</p> : null}
    </div>
  );
}

export function AdminEnrollForm() {
  const router = useRouter();
  const { session, refresh } = useAdminSession();
  const enroll = useApiData("admin-totp-enroll", () => adminApi.totpEnroll());
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<AdminApiError | null>(null);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!code.trim()) return;
    setBusy(true);
    setError(null);
    try {
      await adminApi.totpConfirm(code.trim());
      await refresh(); // the session is now full; the layout routes on to the console
      router.replace("/admin");
    } catch (err) {
      setError(toAdminApiError(err));
      setBusy(false);
    }
  }

  return (
    <AdminAuthShell>
      <h1 className="text-xl font-semibold text-ink">Set up two-factor</h1>
      <p className="mt-1 text-sm text-ink/70">
        Signed in as {session.admin_user.email}. Add this account to an authenticator app, then enter the current code
        to finish. You cannot reach the console until two-factor is confirmed.
      </p>

      {enroll.loading ? (
        <div className="mt-6">
          <LoadingState label="Preparing your two-factor secret…" />
        </div>
      ) : enroll.error && !enroll.data ? (
        <div className="mt-6">
          <ErrorState error={enroll.error} onRetry={enroll.reload} title="Two-factor setup could not start" />
        </div>
      ) : enroll.data ? (
        <div className="mt-6 flex flex-col gap-5">
          <div className="flex flex-col gap-4">
            <CopyField
              label="Setup key"
              value={enroll.data.secret_base32}
              hint="Add a new account in your authenticator app and enter this key manually."
            />
            <CopyField
              label="Setup URI (otpauth)"
              value={enroll.data.otpauth_uri}
              hint="Or paste this URI into an app that imports otpauth links. (No QR code is shown here.)"
            />
          </div>
          <form className="flex flex-col gap-4" onSubmit={onSubmit}>
            <TextField
              label="Authenticator code"
              type="text"
              name="totp_code"
              inputMode="numeric"
              autoComplete="one-time-code"
              required
              maxLength={12}
              value={code}
              onChange={(e) => setCode(e.target.value)}
              hint="Enter the 6-digit code your app shows now."
            />
            <FormError error={error} />
            <Button type="submit" loading={busy} disabled={!code.trim()} className="w-full">
              Confirm and continue
            </Button>
          </form>
          <Alert tone="info">
            Keep this secret private. Anyone with it can generate your codes. You will enter a fresh code each time you
            sign in.
          </Alert>
        </div>
      ) : null}
    </AdminAuthShell>
  );
}
