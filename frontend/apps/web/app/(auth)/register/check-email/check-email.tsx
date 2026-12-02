"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { PENDING_EMAIL_KEY } from "../register-form";

export function CheckEmail() {
  const [email, setEmail] = useState<string | null>(null);

  useEffect(() => {
    try {
      setEmail(sessionStorage.getItem(PENDING_EMAIL_KEY));
    } catch {
      setEmail(null);
    }
  }, []);

  return (
    <>
      <h1 className="text-xl font-semibold text-ink">Check your email</h1>
      <p className="mt-3 text-sm text-ink/80">
        If the details are valid, we sent an email
        {email ? (
          <>
            {" "}
            to <strong className="font-medium break-all text-ink">{email}</strong>
          </>
        ) : null}{" "}
        with a link to confirm your address and set your password.
      </p>
      <ul className="mt-4 list-disc space-y-1 pl-5 text-sm text-ink/70">
        <li>The link works once and expires in 24 hours.</li>
        <li>If nothing arrives in a few minutes, check your spam folder, then register again.</li>
      </ul>
      <div className="mt-6 flex flex-wrap gap-4 text-sm">
        <Link href="/register" className="font-medium text-brand-700 hover:underline">
          Use a different email
        </Link>
        <Link href="/login" className="font-medium text-brand-700 hover:underline">
          Back to sign in
        </Link>
      </div>
    </>
  );
}
