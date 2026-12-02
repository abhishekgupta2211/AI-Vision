"use client";

import { type FormEvent, useEffect, useState } from "react";
import { type ApiError, api, toApiError } from "@/lib/api";
import type { Camera } from "@/lib/types";
import { Button, cx, Dialog, FormError, TextField } from "./ui";

/** Switch for camera forwarding (PATCH /cameras/{id}); reports the stored camera or an error. */
export function ForwardingSwitch({
  camera,
  disabled = false,
  onChange,
  onError,
}: {
  camera: Pick<Camera, "id" | "name" | "forwarding_enabled">;
  disabled?: boolean;
  onChange: (camera: Camera) => void;
  onError?: (error: ApiError) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [optimistic, setOptimistic] = useState<boolean | null>(null);
  const on = optimistic ?? camera.forwarding_enabled;

  async function toggle() {
    const next = !camera.forwarding_enabled;
    setBusy(true);
    setOptimistic(next);
    try {
      const saved = await api.updateCamera(camera.id, { forwarding_enabled: next });
      onChange(saved);
    } catch (err) {
      onError?.(toApiError(err));
    } finally {
      setOptimistic(null);
      setBusy(false);
    }
  }

  return (
    <button
      type="button"
      role="switch"
      aria-checked={on}
      aria-busy={busy || undefined}
      aria-label={`Forward ${camera.name} to the cloud`}
      disabled={disabled || busy}
      onClick={toggle}
      data-testid="forwarding-switch"
      className={cx(
        "relative inline-flex h-6 w-11 shrink-0 items-center rounded-full transition-colors disabled:cursor-not-allowed disabled:opacity-60",
        on ? "bg-brand-600" : "bg-neutral-300",
      )}
    >
      <span
        aria-hidden="true"
        className={cx(
          "inline-block size-5 rounded-full bg-white shadow transition-transform",
          on ? "translate-x-5.5" : "translate-x-0.5",
        )}
      />
    </button>
  );
}

export function RenameCameraDialog({
  camera,
  onClose,
  onSaved,
}: {
  camera: Pick<Camera, "id" | "name"> | null;
  onClose: () => void;
  onSaved: (camera: Camera) => void;
}) {
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  useEffect(() => {
    if (camera) {
      setName(camera.name);
      setBusy(false);
      setError(null);
    }
  }, [camera]);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!camera) return;
    setBusy(true);
    setError(null);
    try {
      onSaved(await api.updateCamera(camera.id, { name: name.trim() }));
    } catch (err) {
      setError(toApiError(err));
      setBusy(false);
    }
  }

  return (
    <Dialog
      open={camera !== null}
      onClose={onClose}
      busy={busy}
      title="Rename camera"
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button type="submit" form="rename-camera-form" loading={busy} disabled={!name.trim()}>
            Save
          </Button>
        </>
      }
    >
      <form id="rename-camera-form" className="flex flex-col gap-4" onSubmit={onSubmit}>
        <TextField
          label="Name"
          name="name"
          required
          maxLength={120}
          value={name}
          onChange={(e) => setName(e.target.value)}
          error={error?.fieldError("name")}
        />
        <FormError error={error && error.fieldErrors.length === 0 ? error : null} />
      </form>
    </Dialog>
  );
}
