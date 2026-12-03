"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { type FormEvent, useState } from "react";
import { Button, cx, ErrorState, FormError, LoadingState, TextField } from "@/components/ui";
import { type ApiError, api, toApiError } from "@/lib/api";
import { ROLE_LABELS } from "@/lib/format";
import { useApiData } from "@/lib/use-api";
import { passwordChecks } from "../register/complete/complete-form";

const MIN_LENGTH = 12;

/** Token errors from either the lookup or the accept call mean the same thing to the person: the link is dead. */
function isDeadToken(error: ApiError | null | undefined): boolean {
  return error?.code === "token_invalid" || error?.code === "already_used";
}

export function AcceptInvite() {
  const router = useRouter();
  const token = useSearchParams().get("token") ?? "";
  const lookup = useApiData(token.length >= 16 ? token : null, (s) => api.lookupInvitation(token, s));

  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  const info = lookup.data;
  const needsAccount = info?.needs_account ?? false;
  const checks = passwordChecks(password);
  const meetsRules = checks.every((c) => !c.required || c.ok);
  const mismatch = confirm.length > 0 && confirm !== password;

  const dead = token.length < 16 || isDeadToken(lookup.error) || isDeadToken(error);

  if (dead) {
    return (
      <>
        <h1 className="text-xl font-semibold text-ink">This invitation cannot be used</h1>
        <p className="mt-2 text-sm text-ink/70">This invitation link is not valid or was already used.</p>
        <Link href="/login" className="mt-6 inline-block text-sm font-medium text-brand-700 hover:underline">
          Go to sign in
        </Link>
      </>
    );
  }

  if (lookup.loading) return <LoadingState label="Checking your invitation…" />;

  if (lookup.error || !info) {
    return (
      <ErrorState
        error={lookup.error ?? toApiError(new Error("The invitation could not be loaded."))}
        onRetry={lookup.reload}
        title="This invitation could not be loaded"
      />
    );
  }

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (needsAccount && (!meetsRules || mismatch || !name.trim())) return;
    setBusy(true);
    setError(null);
    try {
      await api.acceptInvitation({
        token,
        password: needsAccount ? password : undefined,
        display_name: needsAccount ? name.trim() : undefined,
      });
      router.replace("/dashboard");
    } catch (err) {
      setError(toApiError(err));
      setBusy(false);
    }
  }

  const joinDisabled = needsAccount && (!meetsRules || mismatch || !confirm || !name.trim());

  return (
    <>
      <h1 className="text-xl font-semibold text-ink">Join {info.company_name}</h1>
      <p className="mt-1 text-sm text-ink/70">
        You were invited as {ROLE_LABELS[info.role_key] ?? info.role_key}.{" "}
        {needsAccount ? "Set up your account to continue." : "Accept to join the team."}
      </p>
      <form className="mt-6 flex flex-col gap-4" onSubmit={onSubmit}>
        <TextField
          label="Email address"
          type="email"
          name="email"
          autoComplete="username"
          value={info.email}
          readOnly
          disabled
        />
        {needsAccount ? (
          <>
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
                aria-describedby="password-rules"
              />
              <ul id="password-rules" className="grid gap-1 text-xs">
                {checks.map((c) => (
                  <li
                    key={c.label}
                    className={cx("flex items-center gap-1.5", c.ok ? "text-emerald-700" : "text-ink/60")}
                  >
                    <span aria-hidden="true">{c.ok ? "✓" : "○"}</span>
                    <span>
                      {c.label}
                      {c.required ? "" : " (recommended)"}
                      <span className="sr-only">{c.ok ? ": done" : ": not yet"}</span>
                    </span>
                  </li>
                ))}
              </ul>
              <p className="text-xs text-ink/60">Do not use your email address in your password.</p>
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
          </>
        ) : null}
        <FormError error={error && !isDeadToken(error) && error.fieldErrors.length === 0 ? error : null} />
        <Button type="submit" loading={busy} disabled={joinDisabled} className="w-full">
          Join {info.company_name}
        </Button>
      </form>
      <p className="mt-6 text-center text-sm text-ink/70">
        Not you?{" "}
        <Link href="/login" className="font-medium text-brand-700 hover:underline">
          Sign in to a different account
        </Link>
      </p>
    </>
  );
}
