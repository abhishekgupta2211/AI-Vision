"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { type FormEvent, useState } from "react";
import { Alert, Button, cx, FormError, TextField } from "@/components/ui";
import { type ApiError, api, toApiError } from "@/lib/api";
import { PENDING_EMAIL_KEY } from "../register-form";

const MIN_LENGTH = 12;

interface Check {
  label: string;
  ok: boolean;
  required: boolean;
}

/** Hints that mirror the server rules (12 to 256 characters, at least 4 different characters) plus advice. */
export function passwordChecks(password: string): Check[] {
  const classes = [/[a-z]/, /[A-Z]/, /\d/, /[^A-Za-z0-9]/].filter((re) => re.test(password)).length;
  return [
    { label: `At least ${MIN_LENGTH} characters`, ok: password.length >= MIN_LENGTH, required: true },
    { label: "At least 4 different characters", ok: new Set(password).size >= 4, required: true },
    { label: "Mixes letters, numbers or symbols", ok: classes >= 2, required: false },
    { label: "16 characters or more for extra strength", ok: password.length >= 16, required: false },
  ];
}

function strength(password: string): { score: number; label: string } {
  if (!password) return { score: 0, label: "" };
  const checks = passwordChecks(password);
  if (!checks[0].ok || !checks[1].ok) return { score: 1, label: "Too weak" };
  const extra = checks.filter((c) => !c.required && c.ok).length;
  return extra === 2
    ? { score: 4, label: "Strong" }
    : extra === 1
      ? { score: 3, label: "Good" }
      : { score: 2, label: "Fair" };
}

export function CompleteForm() {
  const router = useRouter();
  const token = useSearchParams().get("token") ?? "";
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  const checks = passwordChecks(password);
  const meetsRules = checks.every((c) => !c.required || c.ok);
  const mismatch = confirm.length > 0 && confirm !== password;
  const s = strength(password);

  if (token.length < 16) {
    return (
      <>
        <h1 className="text-xl font-semibold text-ink">This link is not complete</h1>
        <p className="mt-2 text-sm text-ink/70">
          Open the link from your registration email again, or register once more to get a new link.
        </p>
        <Link href="/register" className="mt-6 inline-block text-sm font-medium text-brand-700 hover:underline">
          Register again
        </Link>
      </>
    );
  }

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!meetsRules || mismatch) return;
    setBusy(true);
    setError(null);
    try {
      await api.registerComplete({ token, password, display_name: name.trim() });
      try {
        sessionStorage.removeItem(PENDING_EMAIL_KEY);
      } catch {
        // ignore unavailable storage
      }
      router.replace("/dashboard");
    } catch (err) {
      setError(toApiError(err));
      setBusy(false);
    }
  }

  const linkDead = error?.code === "token_invalid" || error?.code === "already_used";

  return (
    <>
      <h1 className="text-xl font-semibold text-ink">Set up your account</h1>
      <p className="mt-1 text-sm text-ink/70">Your email address is confirmed. Choose your name and a password.</p>
      {linkDead ? (
        <Alert tone="error" className="mt-6" title={error?.userMessage}>
          {error?.code === "already_used" ? (
            <Link href="/login" className="font-medium underline">
              Sign in instead
            </Link>
          ) : (
            <Link href="/register" className="font-medium underline">
              Register again to get a new link
            </Link>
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
            aria-describedby="password-rules"
          />
          <div id="password-rules" className="flex flex-col gap-2">
            <div className="flex items-center gap-2" aria-live="polite">
              <div className="grid flex-1 grid-cols-4 gap-1" aria-hidden="true">
                {[1, 2, 3, 4].map((n) => (
                  <span
                    key={n}
                    className={cx(
                      "h-1.5 rounded-full",
                      s.score >= n
                        ? s.score === 1
                          ? "bg-red-500"
                          : s.score === 2
                            ? "bg-amber-500"
                            : "bg-emerald-500"
                        : "bg-neutral-200",
                    )}
                  />
                ))}
              </div>
              <span className="w-16 text-right text-xs text-ink/70">{s.label}</span>
            </div>
            <ul className="grid gap-1 text-xs">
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
          </div>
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
          Create account
        </Button>
      </form>
    </>
  );
}
