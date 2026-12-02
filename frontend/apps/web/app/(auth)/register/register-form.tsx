"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";
import { Alert, Button, FormError, SelectField, TextField } from "@/components/ui";
import { type ApiError, api, toApiError } from "@/lib/api";
import { COUNTRIES } from "@/lib/countries";
import { useApiData } from "@/lib/use-api";

export const PENDING_EMAIL_KEY = "aiv.register.email";

export function RegisterForm() {
  const router = useRouter();
  const regions = useApiData("regions", (signal) => api.regions(signal));
  const [company, setCompany] = useState("");
  const [country, setCountry] = useState("");
  const [region, setRegion] = useState("");
  const [regionTouched, setRegionTouched] = useState(false);
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  const regionItems = regions.data?.items ?? [];

  function onCountry(code: string) {
    setCountry(code);
    // Suggest the region in the same country until the person picks one themselves.
    if (!regionTouched) {
      const match = regionItems.find((r) => r.country === code);
      if (match) setRegion(match.key);
    }
  }

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.register({ email: email.trim(), company_name: company.trim(), country, home_region: region });
      try {
        sessionStorage.setItem(PENDING_EMAIL_KEY, email.trim());
      } catch {
        // storage can be unavailable (private mode); the next page then omits the address
      }
      router.push("/register/check-email");
    } catch (err) {
      setError(toApiError(err));
      setBusy(false);
    }
  }

  const fieldError = (name: string) => error?.fieldError(name);

  return (
    <>
      <h1 className="text-xl font-semibold text-ink">Register your company</h1>
      <p className="mt-1 text-sm text-ink/70">
        We email you a link to confirm your address. You set your password after that.
      </p>
      <form className="mt-6 flex flex-col gap-4" onSubmit={onSubmit}>
        <TextField
          label="Company name"
          name="company_name"
          autoComplete="organization"
          required
          maxLength={160}
          value={company}
          onChange={(e) => setCompany(e.target.value)}
          error={fieldError("company_name")}
        />
        <SelectField
          label="Country"
          name="country"
          required
          value={country}
          onChange={(e) => onCountry(e.target.value)}
          error={fieldError("country")}
        >
          <option value="" disabled>
            Choose a country
          </option>
          {COUNTRIES.map((c) => (
            <option key={c.code} value={c.code}>
              {c.name}
            </option>
          ))}
        </SelectField>
        <SelectField
          label="Data region"
          name="home_region"
          required
          value={region}
          disabled={regions.loading || !!regions.error}
          onChange={(e) => {
            setRegion(e.target.value);
            setRegionTouched(true);
          }}
          hint="Where your video, events and account data are kept."
          error={fieldError("home_region")}
        >
          <option value="" disabled>
            {regions.loading ? "Loading regions…" : "Choose a region"}
          </option>
          {regionItems.map((r) => (
            <option key={r.key} value={r.key}>
              {r.name}
            </option>
          ))}
        </SelectField>
        {regions.error ? (
          <Alert tone="error">
            The data regions could not be loaded. {regions.error.userMessage}{" "}
            <button type="button" className="font-medium underline" onClick={regions.reload}>
              Try again
            </button>
          </Alert>
        ) : null}
        <TextField
          label="Work email address"
          type="email"
          name="email"
          autoComplete="email"
          required
          maxLength={254}
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          error={fieldError("email")}
        />
        <FormError error={error && error.fieldErrors.length === 0 ? error : null} />
        <Button type="submit" loading={busy} disabled={!country || !region} className="w-full">
          Continue
        </Button>
      </form>
      <p className="mt-6 text-center text-sm text-ink/70">
        Already registered?{" "}
        <Link href="/login" className="font-medium text-brand-700 hover:underline">
          Sign in
        </Link>
      </p>
    </>
  );
}
