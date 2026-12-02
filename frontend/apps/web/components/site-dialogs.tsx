"use client";

import { type FormEvent, useEffect, useState } from "react";
import { type ApiError, api, isApiError, toApiError } from "@/lib/api";
import { COUNTRIES } from "@/lib/countries";
import { browserTimeZone, plural, timeZones } from "@/lib/format";
import type { Site, SiteInput } from "@/lib/types";
import { isCancelled, useReauth } from "./reauth";
import { Alert, Button, Dialog, FormError, SelectField, TextAreaField, TextField } from "./ui";

/** Create (site undefined) or edit a site. Calls onSaved with the stored site. */
export function SiteFormDialog({
  open,
  site,
  defaultCountry,
  onClose,
  onSaved,
}: {
  open: boolean;
  site?: Site;
  defaultCountry?: string;
  onClose: () => void;
  onSaved: (site: Site) => void;
}) {
  const [name, setName] = useState("");
  const [country, setCountry] = useState("");
  const [timezone, setTimezone] = useState("");
  const [address, setAddress] = useState("");
  const [zones, setZones] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  // reset the form each time it opens
  useEffect(() => {
    if (!open) return;
    setName(site?.name ?? "");
    setCountry(site?.country ?? defaultCountry ?? "");
    const tz = site?.timezone ?? browserTimeZone();
    setTimezone(tz);
    setAddress(site?.address ?? "");
    setZones(timeZones([tz]));
    setError(null);
    setBusy(false);
  }, [open, site, defaultCountry]);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const input: SiteInput = {
      name: name.trim(),
      country,
      timezone,
      address: address.trim() ? address.trim() : null,
    };
    try {
      const saved = site ? await api.updateSite(site.id, input) : await api.createSite(input);
      onSaved(saved);
    } catch (err) {
      setError(toApiError(err));
      setBusy(false);
    }
  }

  const formId = site ? `site-form-${site.id}` : "site-form-new";

  return (
    <Dialog
      open={open}
      onClose={onClose}
      busy={busy}
      title={site ? "Edit site" : "Add a site"}
      description={
        site ? undefined : "A site is a location with recorders and an edge device, such as a shop or office."
      }
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button type="submit" form={formId} loading={busy} disabled={!name.trim() || !country || !timezone}>
            {site ? "Save changes" : "Add site"}
          </Button>
        </>
      }
    >
      <form id={formId} className="flex flex-col gap-4" onSubmit={onSubmit}>
        <TextField
          label="Site name"
          name="name"
          required
          maxLength={120}
          value={name}
          onChange={(e) => setName(e.target.value)}
          error={error?.fieldError("name")}
        />
        <SelectField
          label="Country"
          name="country"
          required
          value={country}
          onChange={(e) => setCountry(e.target.value)}
          error={error?.fieldError("country")}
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
          label="Time zone"
          name="timezone"
          required
          value={timezone}
          onChange={(e) => setTimezone(e.target.value)}
          hint="Events and reports for this site use its local time."
          error={error?.fieldError("timezone")}
        >
          {zones.map((z) => (
            <option key={z} value={z}>
              {z.replaceAll("_", " ")}
            </option>
          ))}
        </SelectField>
        <TextAreaField
          label="Address (optional)"
          name="address"
          maxLength={500}
          rows={2}
          value={address}
          onChange={(e) => setAddress(e.target.value)}
          error={error?.fieldError("address")}
        />
        <FormError error={error && error.fieldErrors.length === 0 ? error : null} />
      </form>
    </Dialog>
  );
}

/** Deletes a site after confirmation; re-asks for the password when the API needs it and explains site_not_empty. */
export function DeleteSiteDialog({
  site,
  onClose,
  onDeleted,
}: {
  site: Site | null;
  onClose: () => void;
  onDeleted: (site: Site) => void;
}) {
  const { withReauth } = useReauth();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  useEffect(() => {
    if (site) {
      setBusy(false);
      setError(null);
    }
  }, [site]);

  async function onDelete() {
    if (!site) return;
    setBusy(true);
    setError(null);
    try {
      await withReauth(() => api.deleteSite(site.id));
      onDeleted(site);
    } catch (err) {
      if (!isCancelled(err)) setError(toApiError(err));
      setBusy(false);
    }
  }

  const notEmpty = isApiError(error, "site_not_empty") ? error : null;
  const edges = Number(notEmpty?.body.edges ?? 0);
  const recorders = Number(notEmpty?.body.recorders ?? 0);

  return (
    <Dialog
      open={site !== null}
      onClose={onClose}
      busy={busy}
      title={site ? `Delete ${site.name}?` : "Delete site"}
      description="The site and its settings are removed. This cannot be undone."
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            {notEmpty ? "Close" : "Cancel"}
          </Button>
          {notEmpty ? null : (
            <Button variant="danger" onClick={onDelete} loading={busy}>
              Delete site
            </Button>
          )}
        </>
      }
    >
      {notEmpty ? (
        <Alert tone="warning" title="This site is not empty">
          <p data-testid="site-not-empty">{notEmpty.userMessage}</p>
          {edges || recorders ? (
            <p className="mt-1">
              It still has {plural(edges, "active edge device")} and {plural(recorders, "recorder")}. Revoke its edge
              devices and remove its recorders first.
            </p>
          ) : null}
        </Alert>
      ) : error ? (
        <FormError error={error} />
      ) : null}
    </Dialog>
  );
}
