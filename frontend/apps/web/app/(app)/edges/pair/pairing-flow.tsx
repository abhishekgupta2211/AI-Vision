"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { type FormEvent, useCallback, useEffect, useRef, useState } from "react";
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
  Spinner,
  TextField,
} from "@/components/ui";
import { type ApiError, api, isApiError, toApiError } from "@/lib/api";
import { msUntil, serverNow } from "@/lib/clock";
import { formatCountdown } from "@/lib/format";
import { useSession } from "@/lib/session";
import type { Edge, Pairing } from "@/lib/types";
import { useApiData } from "@/lib/use-api";

const POLL_MS = 3000;
const MAX_CONFIRM_ATTEMPTS = 3;

interface Device {
  name: string | null;
  hostname: string;
  version: string;
}

type Phase =
  | { kind: "choose" }
  | { kind: "resuming"; pairingId: string }
  | { kind: "waiting"; pairingId: string; siteId: string; code: string | null; expiresAt: string }
  | {
      kind: "claimed";
      pairingId: string;
      siteId: string;
      code: string | null;
      expiresAt: string;
      device: Device;
      failures: number;
    }
  | { kind: "success"; siteId: string; edge: Edge }
  | { kind: "ended"; siteId: string | null; reason: "expired" | "rejected" | "cancelled" | "gone" };

const ENDED: Record<
  "expired" | "rejected" | "cancelled" | "gone",
  { title: string; text: string; tone: "warning" | "error" | "info" }
> = {
  expired: {
    title: "The pairing code expired",
    text: "No edge device used the code within 15 minutes. Create a new code to try again.",
    tone: "warning",
  },
  rejected: {
    title: "The pairing was rejected",
    text: "The confirmation code was wrong three times, so this pairing was stopped for safety. Create a new code and check that you read the code from the right edge device.",
    tone: "error",
  },
  cancelled: { title: "Pairing cancelled", text: "The code no longer works. You can create a new one.", tone: "info" },
  gone: {
    title: "This pairing is no longer active",
    text: "It was completed, cancelled or rejected in another window. Create a new code if you still need to pair a device.",
    tone: "info",
  },
};

function toDevice(p: Pairing): Device {
  return { name: p.device_name, hostname: p.device_hostname ?? "", version: p.device_version ?? "" };
}

function Steps({ current }: { current: number }) {
  const steps = ["Choose site", "Enter code on the edge", "Confirm", "Done"];
  return (
    <ol className="mb-6 grid grid-cols-2 gap-2 sm:grid-cols-4" aria-label="Pairing steps">
      {steps.map((label, i) => {
        const n = i + 1;
        const state = n < current ? "done" : n === current ? "current" : "todo";
        return (
          <li
            key={label}
            aria-current={state === "current" ? "step" : undefined}
            className={cx(
              "flex items-center gap-2 rounded-md border px-3 py-2 text-xs font-medium",
              state === "current" && "border-brand-600 bg-brand-50 text-brand-800",
              state === "done" && "border-emerald-200 bg-emerald-50 text-emerald-800",
              state === "todo" && "border-line bg-white text-ink/50",
            )}
          >
            <span aria-hidden="true">{state === "done" ? "✓" : n}</span>
            {label}
          </li>
        );
      })}
    </ol>
  );
}

/** Server time (see lib/clock), ticking every second while `active`: expiry times come from the server, and the
 * client clock may be off by minutes. */
function useNow(active: boolean): number {
  const [now, setNow] = useState(() => serverNow());
  useEffect(() => {
    if (!active) return;
    setNow(serverNow());
    const t = setInterval(() => setNow(serverNow()), 1000);
    return () => clearInterval(t);
  }, [active]);
  return now;
}

export function PairingFlow() {
  const params = useSearchParams();
  const { can } = useSession();
  const sites = useApiData("sites", (s) => api.listSites(s));
  const resumeId = params.get("pairing");
  const [siteId, setSiteId] = useState(params.get("site") ?? "");
  const [phase, setPhase] = useState<Phase>(resumeId ? { kind: "resuming", pairingId: resumeId } : { kind: "choose" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [pollError, setPollError] = useState<ApiError | null>(null);
  const [matchCode, setMatchCode] = useState("");
  const [deviceName, setDeviceName] = useState("");
  const [copied, setCopied] = useState(false);
  const codeInput = useRef<HTMLInputElement>(null);

  const siteItems = sites.data?.items ?? [];
  const siteName = (id: string | null) => siteItems.find((s) => s.id === id)?.name ?? "the site";

  // preselect the only site, or keep a valid ?site= choice
  useEffect(() => {
    if (!sites.data) return;
    setSiteId((current) => {
      if (current && sites.data?.items.some((s) => s.id === current)) return current;
      return sites.data?.items.length === 1 ? sites.data.items[0].id : "";
    });
  }, [sites.data]);

  const active = phase.kind === "waiting" || phase.kind === "claimed" || phase.kind === "resuming";
  const pairingId =
    phase.kind === "waiting" || phase.kind === "claimed" || phase.kind === "resuming" ? phase.pairingId : null;
  const now = useNow(phase.kind === "waiting");

  // the code expires while waiting for the edge
  useEffect(() => {
    if (phase.kind === "waiting" && new Date(phase.expiresAt).getTime() <= now) {
      setPhase({ kind: "ended", siteId: phase.siteId, reason: "expired" });
    }
  }, [phase, now]);

  const applyPairing = useCallback((id: string, item: Pairing | undefined) => {
    setPhase((current) => {
      if (!("pairingId" in current) || current.pairingId !== id) return current;
      if (!item) {
        const site = current.kind === "resuming" ? null : current.siteId;
        const expired = current.kind === "waiting" && msUntil(current.expiresAt) <= 0;
        return { kind: "ended", siteId: site, reason: expired ? "expired" : "gone" };
      }
      if (current.kind === "resuming") {
        if (item.status === "claimed") {
          return {
            kind: "claimed",
            pairingId: id,
            siteId: item.site_id,
            code: null,
            expiresAt: item.expires_at,
            device: toDevice(item),
            failures: item.confirm_failures,
          };
        }
        if (msUntil(item.expires_at) <= 0) {
          return { kind: "ended", siteId: item.site_id, reason: "expired" };
        }
        return { kind: "waiting", pairingId: id, siteId: item.site_id, code: null, expiresAt: item.expires_at };
      }
      if (current.kind === "waiting" && item.status === "claimed") {
        return {
          kind: "claimed",
          pairingId: id,
          siteId: current.siteId,
          code: current.code,
          expiresAt: current.expiresAt,
          device: toDevice(item),
          failures: item.confirm_failures,
        };
      }
      return current;
    });
  }, []);

  // poll GET /edge-pairings every 3 s while a pairing is open
  useEffect(() => {
    if (!active || !pairingId) return;
    const ctrl = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    const poll = async () => {
      try {
        const list = await api.listPairings(ctrl.signal);
        if (ctrl.signal.aborted) return;
        setPollError(null);
        applyPairing(
          pairingId,
          list.items.find((p) => p.id === pairingId),
        );
      } catch (err) {
        if (ctrl.signal.aborted) return;
        setPollError(toApiError(err));
      }
      if (!ctrl.signal.aborted) timer = setTimeout(poll, POLL_MS);
    };
    poll();
    return () => {
      ctrl.abort();
      if (timer) clearTimeout(timer);
    };
  }, [active, pairingId, applyPairing]);

  // when the edge has claimed the code: suggest its name and move focus to the confirmation-code field
  const prefilledFor = useRef<string | null>(null);
  useEffect(() => {
    if (phase.kind === "claimed" && prefilledFor.current !== phase.pairingId) {
      prefilledFor.current = phase.pairingId;
      setDeviceName(phase.device.name ?? "");
      codeInput.current?.focus();
    }
  }, [phase]);

  async function createCode() {
    if (!siteId) return;
    setBusy(true);
    setError(null);
    setMatchCode("");
    setCopied(false);
    try {
      const created = await api.createPairingCode(siteId);
      setPhase({
        kind: "waiting",
        pairingId: created.pairing_id,
        siteId,
        code: created.code,
        expiresAt: created.expires_at,
      });
    } catch (err) {
      setError(toApiError(err));
    } finally {
      setBusy(false);
    }
  }

  async function cancel() {
    if (phase.kind !== "waiting" && phase.kind !== "claimed") return;
    setBusy(true);
    setError(null);
    try {
      await api.cancelPairing(phase.pairingId);
      setPhase({ kind: "ended", siteId: phase.siteId, reason: "cancelled" });
    } catch (err) {
      const e = toApiError(err);
      if (e.code === "conflict" || e.code === "not_found")
        setPhase({ kind: "ended", siteId: phase.siteId, reason: "gone" });
      else setError(e);
    } finally {
      setBusy(false);
    }
  }

  async function confirm(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (phase.kind !== "claimed") return;
    if (!/^\d{6}$/.test(matchCode)) {
      setError(null);
      return;
    }
    setBusy(true);
    setError(null);
    const rename = deviceName.trim() && deviceName.trim() !== (phase.device.name ?? "") ? deviceName.trim() : undefined;
    try {
      const edge = await api.confirmPairing(phase.pairingId, matchCode, rename);
      setPhase({ kind: "success", siteId: phase.siteId, edge });
    } catch (err) {
      const apiErr = toApiError(err);
      if (isApiError(apiErr, "match_code_mismatch")) {
        setPhase({ ...phase, failures: phase.failures + 1 });
        setMatchCode("");
        setError(apiErr);
        codeInput.current?.focus();
      } else if (isApiError(apiErr, "pairing_rejected")) {
        setPhase({ kind: "ended", siteId: phase.siteId, reason: "rejected" });
      } else if (apiErr.code === "conflict" || apiErr.code === "not_found") {
        setPhase({ kind: "ended", siteId: phase.siteId, reason: "gone" });
      } else {
        setError(apiErr);
      }
    } finally {
      setBusy(false);
    }
  }

  async function copyCode(code: string) {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  }

  function restart(nextSite: string | null) {
    setError(null);
    setMatchCode("");
    setDeviceName("");
    if (nextSite) setSiteId(nextSite);
    setPhase({ kind: "choose" });
  }

  if (!can("edge.pair")) {
    return (
      <>
        <PageHeader title="Pair an edge device" back={{ href: "/edges", label: "Edge devices" }} />
        <Card>
          <EmptyState
            title="You cannot pair edge devices"
            description="Ask a company admin or site manager to pair the device."
          />
        </Card>
      </>
    );
  }

  const stepNumber =
    phase.kind === "choose"
      ? 1
      : phase.kind === "waiting" || phase.kind === "resuming"
        ? 2
        : phase.kind === "claimed"
          ? 3
          : phase.kind === "success"
            ? 4
            : 1;

  return (
    <>
      <PageHeader
        title="Pair an edge device"
        description="Connect the AI Vision Edge Connector on a site PC to your account with a one-time code."
        back={{ href: "/edges", label: "Edge devices" }}
      />
      <Steps current={stepNumber} />

      <Card className="max-w-2xl">
        {phase.kind === "choose" ? (
          sites.loading ? (
            <LoadingState label="Loading sites…" />
          ) : sites.error && !sites.data ? (
            <ErrorState error={sites.error} onRetry={sites.reload} />
          ) : siteItems.length === 0 ? (
            <EmptyState
              title="Add a site first"
              description="An edge device belongs to one site. Add the site where the PC and recorder are."
              action={<LinkButton href="/sites">Go to sites</LinkButton>}
            />
          ) : (
            <div className="flex flex-col gap-4">
              <SelectField label="Site" name="site" value={siteId} onChange={(e) => setSiteId(e.target.value)} required>
                <option value="" disabled>
                  Choose the site of the edge device
                </option>
                {siteItems.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                  </option>
                ))}
              </SelectField>
              <p className="text-sm text-ink/70">
                The code works once and expires after 15 minutes. Only create it when you are at the edge PC or can
                reach the person who is.
              </p>
              <FormError error={error} />
              <div>
                <Button onClick={createCode} loading={busy} disabled={!siteId}>
                  Create pairing code
                </Button>
              </div>
            </div>
          )
        ) : null}

        {phase.kind === "resuming" ? <LoadingState label="Loading the pairing…" /> : null}

        {phase.kind === "waiting" ? (
          <div className="flex flex-col gap-5">
            <div>
              <p className="text-sm text-ink/70">
                Pairing code for <strong className="font-medium text-ink">{siteName(phase.siteId)}</strong>
              </p>
              {phase.code ? (
                <div className="mt-2 flex flex-wrap items-center gap-3">
                  <output
                    data-testid="pairing-code"
                    aria-label="Pairing code"
                    className="rounded-lg border-2 border-dashed border-brand-200 bg-brand-50 px-5 py-3 font-mono text-3xl font-semibold tracking-[0.2em] text-brand-800 select-all"
                  >
                    {phase.code}
                  </output>
                  <Button variant="secondary" size="sm" onClick={() => phase.code && copyCode(phase.code)}>
                    {copied ? "Copied" : "Copy code"}
                  </Button>
                </div>
              ) : (
                <p className="mt-2 text-sm text-ink/80">
                  The code was shown when it was created. It is not shown again.
                </p>
              )}
            </div>
            <ol className="list-decimal space-y-1 pl-5 text-sm text-ink/80">
              <li>On the edge PC, open AI Vision Edge Connector.</li>
              <li>Choose Pair with AI Vision and enter the code.</li>
              <li>The edge then shows a 6-digit confirmation code. Keep it ready.</li>
            </ol>
            <div className="flex flex-wrap items-center gap-3 text-sm">
              <span className="inline-flex items-center gap-2 text-ink/80" aria-live="polite">
                <Spinner className="size-4 text-brand-600" />
                Waiting for the edge device…
              </span>
              <span className="text-ink/60" data-testid="pairing-countdown">
                Expires in{" "}
                <span className="font-mono font-medium text-ink tabular-nums" aria-live="off">
                  {formatCountdown((new Date(phase.expiresAt).getTime() - now) / 1000)}
                </span>
              </span>
            </div>
            {pollError ? (
              <Alert tone="warning">Checking the pairing failed ({pollError.userMessage}). Retrying…</Alert>
            ) : null}
            <FormError error={error} />
            <div>
              <Button variant="secondary" onClick={cancel} loading={busy}>
                Cancel pairing
              </Button>
            </div>
          </div>
        ) : null}

        {phase.kind === "claimed" ? (
          <form className="flex flex-col gap-5" onSubmit={confirm}>
            <Alert tone="info" title="An edge device used the code">
              <dl className="mt-1 grid grid-cols-[auto_1fr] gap-x-4 gap-y-0.5">
                <dt className="text-ink/70">Device</dt>
                <dd className="font-medium" data-testid="claimed-device-name">
                  {phase.device.name ?? "Unnamed device"}
                </dd>
                <dt className="text-ink/70">Host name</dt>
                <dd className="font-medium" data-testid="claimed-device-hostname">
                  {phase.device.hostname || "—"}
                </dd>
                {phase.device.version ? (
                  <>
                    <dt className="text-ink/70">Version</dt>
                    <dd>{phase.device.version}</dd>
                  </>
                ) : null}
              </dl>
            </Alert>
            <p className="text-sm text-ink/80">
              Check that this is your device, then type the 6-digit code shown on its screen. If you do not recognise
              the device, cancel the pairing.
            </p>
            <TextField
              ref={codeInput}
              label="Confirmation code"
              name="match_code"
              inputMode="numeric"
              autoComplete="one-time-code"
              pattern="\d{6}"
              maxLength={6}
              required
              value={matchCode}
              onChange={(e) => setMatchCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
              className="max-w-48 font-mono text-lg tracking-[0.3em]"
              hint="6 digits, shown on the edge device."
              error={
                error?.code === "match_code_mismatch"
                  ? `${error.userMessage} ${Math.max(0, MAX_CONFIRM_ATTEMPTS - phase.failures)} ${
                      MAX_CONFIRM_ATTEMPTS - phase.failures === 1 ? "attempt" : "attempts"
                    } left.`
                  : undefined
              }
            />
            <TextField
              label="Device name"
              name="device_name"
              maxLength={120}
              value={deviceName}
              onChange={(e) => setDeviceName(e.target.value)}
              hint="How the device appears in AI Vision. You can change it later."
            />
            {pollError ? <Alert tone="warning">Checking the pairing failed. Retrying…</Alert> : null}
            <FormError error={isApiError(error, "match_code_mismatch") ? null : error} />
            <div className="flex flex-wrap gap-2">
              <Button type="submit" loading={busy} disabled={matchCode.length !== 6}>
                Confirm pairing
              </Button>
              <Button variant="secondary" onClick={cancel} disabled={busy}>
                Cancel pairing
              </Button>
            </div>
          </form>
        ) : null}

        {phase.kind === "success" ? (
          <div className="flex flex-col gap-4" data-testid="pairing-success">
            <Alert tone="success" title="Edge device paired">
              <strong className="font-medium">{phase.edge.name}</strong> is now connected to {siteName(phase.siteId)}.
              It reports its recorders and cameras in a moment.
            </Alert>
            <div className="flex flex-wrap gap-2">
              <LinkButton href="/edges">View edge devices</LinkButton>
              <LinkButton href={`/sites/${phase.siteId}`} variant="secondary">
                Open site
              </LinkButton>
              <Button variant="ghost" onClick={() => restart(phase.siteId)}>
                Pair another device
              </Button>
            </div>
          </div>
        ) : null}

        {phase.kind === "ended" ? (
          <div className="flex flex-col gap-4" data-testid={`pairing-${phase.reason}`}>
            <Alert tone={ENDED[phase.reason].tone} title={ENDED[phase.reason].title}>
              {ENDED[phase.reason].text}
            </Alert>
            <div className="flex flex-wrap gap-2">
              <Button onClick={() => restart(phase.siteId)}>Create a new code</Button>
              <Link
                href="/edges"
                className="inline-flex h-10 items-center px-2 text-sm font-medium text-brand-700 hover:underline"
              >
                Back to edge devices
              </Link>
            </div>
          </div>
        ) : null}
      </Card>
    </>
  );
}
