"use client";

import { type FormEvent, useState } from "react";
import {
  Alert,
  Button,
  Card,
  cx,
  EmptyState,
  ErrorState,
  FormError,
  LinkButton,
  LoadingState,
  PageHeader,
  SelectField,
  TextField,
} from "@/components/ui";
import { WhepPlayer } from "@/components/whep-player";
import { ZoneEditor } from "@/components/zone-editor";
import { type ApiError, api, toApiError } from "@/lib/api";
import { MODULE_LABELS } from "@/lib/events";
import { useSession } from "@/lib/session";
import type { AiConfig, AiConfigInput, AiModuleKey, Camera, ZonePoint } from "@/lib/types";
import { useApiData } from "@/lib/use-api";
import { moduleNeedsZone, moduleUsesZone, toCoord, zoneProblem } from "@/lib/zone";

interface FormState {
  enabled: boolean;
  module: AiModuleKey;
  /** Percent, as typed. */
  confidence: string;
  /** Seconds, as typed. */
  minDuration: string;
  /** Seconds, as typed. */
  cooldown: string;
  zone: ZonePoint[];
}

type Field = "module" | "confidence" | "minDuration" | "cooldown" | "zone";
type Errors = Partial<Record<Field, string>>;

const FIELD_IDS: Partial<Record<Field, string>> = {
  module: "ai-module",
  confidence: "ai-confidence",
  minDuration: "ai-min-duration",
  cooldown: "ai-cooldown",
};

/** API field names (the first part of a validation error's field) to form fields. */
const API_FIELDS: Record<string, Field> = {
  module_key: "module",
  confidence: "confidence",
  min_duration_ms: "minDuration",
  cooldown_s: "cooldown",
  zone: "zone",
};

function fromConfig(c: AiConfig): FormState {
  return {
    enabled: c.enabled,
    module: c.module_key === "person_detection" ? "person_detection" : "restricted_zone_intrusion",
    confidence: String(Math.round(c.confidence * 100)),
    minDuration: String(c.min_duration_ms / 1000),
    cooldown: String(c.cooldown_s),
    zone: (c.zone ?? []).map(([x, y]) => [x, y] as ZonePoint),
  };
}

function numberIn(text: string, min: number, max: number, integer = false): number | null {
  if (text.trim() === "") return null;
  const n = Number(text);
  if (!Number.isFinite(n) || n < min || n > max || (integer && !Number.isInteger(n))) return null;
  return n;
}

/** The same rules as the API (api/events.py AiConfigIn and put_ai_config), with messages for this form. */
function validate(f: FormState): { errors: Errors; input?: AiConfigInput } {
  const errors: Errors = {};
  const confidence = numberIn(f.confidence, 10, 95);
  if (confidence === null) errors.confidence = "Enter a confidence between 10 and 95.";
  const duration = numberIn(f.minDuration, 0, 60);
  if (duration === null) errors.minDuration = "Enter a duration between 0 and 60 seconds.";
  const cooldown = numberIn(f.cooldown, 5, 3600, true);
  if (cooldown === null) errors.cooldown = "Enter a whole number of seconds between 5 and 3600.";
  // both modules honour a zone (lib/zone.ts moduleUsesZone); only intrusion detection that is on needs one, person
  // detection without one covers the whole frame
  const usesZone = moduleUsesZone(f.module);
  const problem = usesZone ? zoneProblem(f.zone) : undefined;
  if (problem) errors.zone = problem;
  else if (moduleNeedsZone(f.module) && f.enabled && f.zone.length === 0) {
    errors.zone = "Draw a zone for intrusion detection.";
  }
  if (confidence === null || duration === null || cooldown === null || Object.keys(errors).length) return { errors };
  return {
    errors,
    input: {
      enabled: f.enabled,
      module_key: f.module,
      confidence: Math.round(confidence) / 100,
      min_duration_ms: Math.round(duration * 1000),
      cooldown_s: cooldown,
      zone: usesZone && f.zone.length ? f.zone.map(([x, y]) => [toCoord(x), toCoord(y)] as ZonePoint) : null,
    },
  };
}

function serverErrors(error: ApiError): Errors {
  const errors: Errors = {};
  for (const fe of error.fieldErrors) {
    const field = API_FIELDS[fe.field.split(".")[0]];
    if (field && !errors[field]) errors[field] = fe.message;
  }
  return errors;
}

function sameForm(a: FormState, b: FormState): boolean {
  return JSON.stringify(a) === JSON.stringify(b);
}

export function AiSettings({ cameraId }: { cameraId: string }) {
  const { can } = useSession();
  const canRead = can("ai.read");
  const camera = useApiData(`camera:${cameraId}`, (s) => api.getCamera(cameraId, s));
  const config = useApiData(canRead && camera.data ? `ai:${cameraId}` : null, (s) => api.getAiConfig(cameraId, s));

  if (camera.loading) return <LoadingState label="Loading camera…" />;
  if (camera.error && !camera.data) {
    if (camera.error.status === 404 || camera.error.status === 422) {
      return (
        <Card>
          <EmptyState
            title="Camera not found"
            description="This camera does not exist or you do not have access to it."
            action={<LinkButton href="/cameras">Back to cameras</LinkButton>}
          />
        </Card>
      );
    }
    return (
      <Card>
        <ErrorState error={camera.error} onRetry={camera.reload} />
      </Card>
    );
  }
  const cam = camera.data;
  if (!cam) return null;
  const header = (
    <PageHeader
      back={{ href: `/cameras/${cam.id}`, label: cam.name }}
      title="AI detection"
      description={`What to detect on ${cam.name}, and where.`}
    />
  );

  if (!canRead) {
    return (
      <>
        {header}
        <Card>
          <EmptyState title="AI settings are not available" description="Your role does not include AI settings." />
        </Card>
      </>
    );
  }

  return (
    <>
      {header}
      {config.loading ? (
        <LoadingState label="Loading AI settings…" />
      ) : config.error && !config.data ? (
        <Card>
          <ErrorState error={config.error} onRetry={config.reload} />
        </Card>
      ) : config.data ? (
        <AiForm camera={cam} config={config.data} canManage={can("ai.manage")} canLive={can("live.view")} />
      ) : null}
    </>
  );
}

function AiForm({
  camera,
  config,
  canManage,
  canLive,
}: {
  camera: Camera;
  config: AiConfig;
  canManage: boolean;
  canLive: boolean;
}) {
  const [form, setForm] = useState<FormState>(() => fromConfig(config));
  const [baseline, setBaseline] = useState<FormState>(() => fromConfig(config));
  const [errors, setErrors] = useState<Errors>({});
  const [saving, setSaving] = useState(false);
  const [savedVersion, setSavedVersion] = useState<number | null>(null);
  const [saveError, setSaveError] = useState<ApiError | null>(null);
  const [invalid, setInvalid] = useState(false);
  const [showLive, setShowLive] = useState(true);
  const liveAvailable = canLive && camera.forwarding_enabled;
  const dirty = !sameForm(form, baseline);

  function update(patch: Partial<FormState>, clear: Field[]) {
    setForm((f) => ({ ...f, ...patch }));
    setSavedVersion(null);
    setInvalid(false);
    setErrors((e) => {
      const next = { ...e };
      for (const field of clear) delete next[field];
      return next;
    });
  }

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!canManage || saving) return;
    setSavedVersion(null);
    setSaveError(null);
    const { errors: found, input } = validate(form);
    setErrors(found);
    if (!input) {
      setInvalid(true);
      const first = (["module", "confidence", "minDuration", "cooldown"] as Field[]).find((f) => found[f]);
      const id = first ? FIELD_IDS[first] : undefined;
      if (id) document.getElementById(id)?.focus();
      return;
    }
    setInvalid(false);
    setSaving(true);
    try {
      const saved = await api.putAiConfig(camera.id, input);
      const next = fromConfig(saved);
      setForm(next);
      setBaseline(next);
      setSavedVersion(saved.config_version);
    } catch (err) {
      const error = toApiError(err);
      const fields = serverErrors(error);
      setErrors(fields);
      if (Object.keys(fields).length) setInvalid(true);
      else setSaveError(error);
    } finally {
      setSaving(false);
    }
  }

  const readOnly = !canManage;
  const usesZone = moduleUsesZone(form.module);
  const emptyZoneText = !usesZone
    ? "Detect in the whole frame."
    : !moduleNeedsZone(form.module)
      ? readOnly
        ? "Detect in the whole frame. No zone drawn."
        : "Detect in the whole frame. To watch only part of the picture, click on it to draw a zone."
      : readOnly
        ? "No zone drawn."
        : "No zone yet. Click on the picture to draw the restricted zone.";

  return (
    <form onSubmit={onSubmit} noValidate className="flex flex-col gap-6">
      {readOnly ? (
        <Alert tone="info">
          You can view these settings. Changing them needs a role with AI management, such as site manager or company
          admin.
        </Alert>
      ) : null}
      {!camera.forwarding_enabled ? (
        <Alert tone="warning" title="Forwarding is off for this camera">
          AI detection runs only on cameras forwarded to the cloud. Turn forwarding on on the camera page.
        </Alert>
      ) : null}

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <Card
          title="Zone"
          className="xl:col-span-2"
          actions={
            liveAvailable ? (
              <Button variant="ghost" size="sm" onClick={() => setShowLive((v) => !v)}>
                {showLive ? "Hide live video" : "Show live video"}
              </Button>
            ) : null
          }
        >
          <ZoneEditor
            points={usesZone ? form.zone : []}
            onChange={readOnly || !usesZone ? undefined : (zone) => update({ zone }, ["zone"])}
            frameWidth={camera.width}
            frameHeight={camera.height}
            background={
              liveAvailable && showLive ? (
                <WhepPlayer cameraId={camera.id} cameraName={camera.name} variant="background" />
              ) : undefined
            }
            emptyText={emptyZoneText}
            error={errors.zone}
          />
        </Card>

        <Card title="Settings">
          <div className="flex flex-col gap-5">
            <div className="flex items-start justify-between gap-4">
              <div>
                <p className="text-sm font-medium text-ink">Status</p>
                <p className="text-sm text-ink/70" data-testid="ai-state">
                  {form.enabled ? "On" : "Off"}
                </p>
              </div>
              <button
                type="button"
                role="switch"
                aria-checked={form.enabled}
                aria-label="AI detection"
                disabled={readOnly}
                onClick={() => update({ enabled: !form.enabled }, ["zone"])}
                className={cx(
                  "relative inline-flex h-6 w-11 shrink-0 items-center rounded-full transition-colors disabled:cursor-not-allowed disabled:opacity-60",
                  form.enabled ? "bg-brand-600" : "bg-neutral-300",
                )}
              >
                <span
                  aria-hidden="true"
                  className={cx(
                    "inline-block size-5 rounded-full bg-white shadow transition-transform",
                    form.enabled ? "translate-x-5.5" : "translate-x-0.5",
                  )}
                />
              </button>
            </div>

            <SelectField
              id={FIELD_IDS.module}
              label="Detection"
              value={form.module}
              disabled={readOnly}
              error={errors.module}
              hint={
                form.module === "restricted_zone_intrusion"
                  ? "An event when a person enters the zone."
                  : "An event when a person is seen in the frame, or inside the zone when one is drawn."
              }
              onChange={(e) =>
                update(
                  {
                    module: e.target.value === "person_detection" ? "person_detection" : "restricted_zone_intrusion",
                  },
                  ["module", "zone"],
                )
              }
            >
              <option value="restricted_zone_intrusion">{MODULE_LABELS.restricted_zone_intrusion}</option>
              <option value="person_detection">{MODULE_LABELS.person_detection}</option>
            </SelectField>

            <TextField
              id={FIELD_IDS.confidence}
              label="Confidence (%)"
              type="number"
              inputMode="numeric"
              min={10}
              max={95}
              step={1}
              value={form.confidence}
              disabled={readOnly}
              error={errors.confidence}
              hint="10 to 95. Lower finds more, with more false alarms."
              onChange={(e) => update({ confidence: e.target.value }, ["confidence"])}
            />
            <TextField
              id={FIELD_IDS.minDuration}
              label="Minimum duration (seconds)"
              type="number"
              inputMode="decimal"
              min={0}
              max={60}
              step={0.1}
              value={form.minDuration}
              disabled={readOnly}
              error={errors.minDuration}
              hint="0 to 60. How long a person must be seen before an event is raised."
              onChange={(e) => update({ minDuration: e.target.value }, ["minDuration"])}
            />
            <TextField
              id={FIELD_IDS.cooldown}
              label="Cooldown (seconds)"
              type="number"
              inputMode="numeric"
              min={5}
              max={3600}
              step={1}
              value={form.cooldown}
              disabled={readOnly}
              error={errors.cooldown}
              hint="5 to 3600. The least time between two events of this camera."
              onChange={(e) => update({ cooldown: e.target.value }, ["cooldown"])}
            />
          </div>
        </Card>
      </div>

      {canManage ? (
        <div className="flex flex-col gap-3">
          {invalid ? <Alert tone="error">The settings were not saved. Fix the problems marked above.</Alert> : null}
          <FormError error={saveError} />
          {savedVersion !== null ? <Alert tone="success">Saved. Configuration version {savedVersion}.</Alert> : null}
          <div className="flex flex-wrap items-center gap-3">
            <Button type="submit" loading={saving}>
              Save
            </Button>
            {dirty ? <span className="text-sm text-ink/60">You have unsaved changes.</span> : null}
            {!dirty && config.config_version === 0 && savedVersion === null ? (
              <span className="text-sm text-ink/60">AI detection has not been set up for this camera yet.</span>
            ) : null}
          </div>
        </div>
      ) : null}
    </form>
  );
}
