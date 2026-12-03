"use client";

import { type FormEvent, useEffect, useRef, useState } from "react";
import {
  Alert,
  Button,
  Card,
  DescriptionList,
  Dialog,
  ErrorState,
  FormError,
  LoadingState,
  PageHeader,
  SelectField,
  TextAreaField,
  TextField,
} from "@/components/ui";
import {
  AdminApiError,
  adminApi,
  isAdminApiError,
  type SuspendMode,
  type TenantStatusResult,
  toAdminApiError,
} from "@/lib/admin-api";
import { formatDateTime } from "@/lib/format";
import { useApiData } from "@/lib/use-api";
import { useAdminSession } from "../../../admin-session";
import { profileLabel, ServiceProfileBadge, statusLabel, TenantStatusBadge } from "../tenant-badges";

const REAUTH_CANCELLED = "reauth_cancelled";

type RunWithReauth = (action: () => Promise<TenantStatusResult>) => Promise<TenantStatusResult>;

export function AdminTenantDetail({ tenantId }: { tenantId: string }) {
  const { session } = useAdminSession();
  const tenant = useApiData(`admin-tenant:${tenantId}`, (s) => adminApi.getTenant(tenantId, s));

  const [suspendOpen, setSuspendOpen] = useState(false);
  const [activateOpen, setActivateOpen] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  // Admin re-auth: suspend/activate need a fresh password check (D-044). On 403 reauth_required we ask once and retry.
  const [reauthOpen, setReauthOpen] = useState(false);
  const [reauthPassword, setReauthPassword] = useState("");
  const [reauthBusy, setReauthBusy] = useState(false);
  const [reauthError, setReauthError] = useState<AdminApiError | null>(null);
  const reauthResolver = useRef<((ok: boolean) => void) | null>(null);

  const askReauth = () =>
    new Promise<boolean>((resolve) => {
      reauthResolver.current = resolve;
      setReauthPassword("");
      setReauthError(null);
      setReauthOpen(true);
    });
  const finishReauth = (ok: boolean) => {
    setReauthOpen(false);
    setReauthBusy(false);
    setReauthPassword("");
    const resolve = reauthResolver.current;
    reauthResolver.current = null;
    resolve?.(ok);
  };

  async function onReauthSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setReauthBusy(true);
    setReauthError(null);
    try {
      await adminApi.reauth(reauthPassword);
      finishReauth(true);
    } catch (err) {
      setReauthError(toAdminApiError(err));
      setReauthBusy(false);
    }
  }

  const runWithReauth: RunWithReauth = async (action) => {
    try {
      return await action();
    } catch (err) {
      if (!isAdminApiError(err, "reauth_required")) throw err;
      const ok = await askReauth();
      if (!ok) throw new AdminApiError({ status: 0, code: REAUTH_CANCELLED, title: "Cancelled." });
      return await action();
    }
  };

  const item = tenant.data;

  if (tenant.loading) {
    return (
      <>
        <PageHeader title="Tenant" back={{ href: "/admin/tenants", label: "Tenants" }} />
        <Card>
          <LoadingState label="Loading tenant…" />
        </Card>
      </>
    );
  }

  if (tenant.error && !item) {
    const notFound = isAdminApiError(tenant.error, "not_found");
    return (
      <>
        <PageHeader title="Tenant" back={{ href: "/admin/tenants", label: "Tenants" }} />
        <Card>
          <ErrorState
            error={tenant.error}
            onRetry={notFound ? undefined : tenant.reload}
            title={notFound ? "This tenant was not found" : "This tenant could not be loaded"}
          />
        </Card>
      </>
    );
  }

  if (!item) return null;

  const isActive = item.status === "active";

  function applyResult(result: TenantStatusResult) {
    tenant.mutate((c) => (c ? { ...c, status: result.status, service_profile: result.service_profile } : c));
    setNotice(
      `${item?.name ?? "This tenant"} is now ${statusLabel(result.status)} (${profileLabel(result.service_profile)}).`,
    );
  }

  return (
    <>
      <PageHeader
        title={item.name}
        description={`Ref ${item.ref}`}
        back={{ href: "/admin/tenants", label: "Tenants" }}
        actions={
          isActive ? (
            <Button
              variant="danger"
              onClick={() => {
                setNotice(null);
                setSuspendOpen(true);
              }}
            >
              Suspend tenant
            </Button>
          ) : (
            <Button
              onClick={() => {
                setNotice(null);
                setActivateOpen(true);
              }}
            >
              Reactivate tenant
            </Button>
          )
        }
      />

      {notice ? (
        <Alert tone="success" className="mb-4">
          {notice}
        </Alert>
      ) : null}

      <Card title="Account" className="mb-6">
        <DescriptionList
          items={[
            { label: "Status", value: <TenantStatusBadge status={item.status} /> },
            { label: "Service profile", value: <ServiceProfileBadge profile={item.service_profile} /> },
            { label: "Reference", value: <span className="font-mono text-xs">{item.ref}</span> },
            { label: "Country", value: item.country },
            { label: "Home region", value: item.home_region },
            { label: "Created", value: formatDateTime(item.created_at) },
          ]}
        />
      </Card>

      <Card title="Totals" className="mb-6">
        <DescriptionList
          items={[
            { label: "Sites", value: item.counts.sites.toLocaleString("en") },
            { label: "Cameras", value: item.counts.cameras.toLocaleString("en") },
            { label: "Edge devices", value: item.counts.edges.toLocaleString("en") },
            { label: "Users", value: item.counts.users.toLocaleString("en") },
            { label: "Events (24h)", value: item.event_count_24h.toLocaleString("en") },
          ]}
        />
      </Card>

      <Alert tone="info">
        These are account totals only. The platform console never opens this tenant's cameras, live view, events or
        recordings.
      </Alert>

      <SuspendDialog
        open={suspendOpen}
        tenantId={tenantId}
        tenantName={item.name}
        run={runWithReauth}
        onClose={() => setSuspendOpen(false)}
        onDone={(result) => {
          setSuspendOpen(false);
          applyResult(result);
        }}
      />
      <ActivateDialog
        open={activateOpen}
        tenantId={tenantId}
        tenantName={item.name}
        run={runWithReauth}
        onClose={() => setActivateOpen(false)}
        onDone={(result) => {
          setActivateOpen(false);
          applyResult(result);
        }}
      />

      <Dialog
        open={reauthOpen}
        onClose={() => finishReauth(false)}
        busy={reauthBusy}
        title="Confirm your password"
        description="Suspending or reactivating a tenant needs a recent password check. You will not be asked again for a few minutes."
        footer={
          <>
            <Button variant="secondary" onClick={() => finishReauth(false)} disabled={reauthBusy}>
              Cancel
            </Button>
            <Button type="submit" form="admin-reauth-form" loading={reauthBusy} disabled={!reauthPassword}>
              Confirm
            </Button>
          </>
        }
      >
        <form id="admin-reauth-form" className="flex flex-col gap-4" onSubmit={onReauthSubmit}>
          <input type="hidden" name="username" autoComplete="username" value={session.admin_user.email} readOnly />
          <TextField
            label="Password"
            type="password"
            name="password"
            autoComplete="current-password"
            required
            value={reauthPassword}
            onChange={(e) => setReauthPassword(e.target.value)}
            error={reauthError?.code === "invalid_credentials" ? "The password is not correct." : undefined}
          />
          <FormError error={reauthError && reauthError.code !== "invalid_credentials" ? reauthError : null} />
        </form>
      </Dialog>
    </>
  );
}

function ActionError({ error }: { error: AdminApiError | null }) {
  if (!error || error.code === REAUTH_CANCELLED) return null;
  return (
    <Alert tone="error">
      {error.userMessage}
      {error.requestId ? <span className="mt-1 block text-xs opacity-70">Request {error.requestId}</span> : null}
    </Alert>
  );
}

function SuspendDialog({
  open,
  tenantId,
  tenantName,
  run,
  onClose,
  onDone,
}: {
  open: boolean;
  tenantId: string;
  tenantName: string;
  run: RunWithReauth;
  onClose: () => void;
  onDone: (result: TenantStatusResult) => void;
}) {
  const [reason, setReason] = useState("");
  const [mode, setMode] = useState<SuspendMode>("read_only");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<AdminApiError | null>(null);

  useEffect(() => {
    if (open) {
      setReason("");
      setMode("read_only");
      setBusy(false);
      setError(null);
    }
  }, [open]);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!reason.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const result = await run(() => adminApi.suspendTenant(tenantId, { reason: reason.trim(), mode }));
      onDone(result);
    } catch (err) {
      if (!isAdminApiError(err, REAUTH_CANCELLED)) setError(toAdminApiError(err));
      setBusy(false);
    }
  }

  return (
    <Dialog
      open={open}
      onClose={onClose}
      busy={busy}
      title={`Suspend ${tenantName}?`}
      description="Read only keeps live view but blocks changes; blocked stops platform access. The recorder keeps recording locally either way."
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button variant="danger" type="submit" form="suspend-tenant-form" loading={busy} disabled={!reason.trim()}>
            Suspend tenant
          </Button>
        </>
      }
    >
      <form id="suspend-tenant-form" className="flex flex-col gap-4" onSubmit={onSubmit}>
        <SelectField label="Mode" name="mode" value={mode} onChange={(e) => setMode(e.target.value as SuspendMode)}>
          <option value="read_only">Read only — live view stays, changes blocked</option>
          <option value="blocked">Blocked — no platform access</option>
        </SelectField>
        <TextAreaField
          label="Reason"
          name="reason"
          required
          maxLength={500}
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          hint="Recorded on the tenant's account for other operators."
        />
        <ActionError error={error} />
      </form>
    </Dialog>
  );
}

function ActivateDialog({
  open,
  tenantId,
  tenantName,
  run,
  onClose,
  onDone,
}: {
  open: boolean;
  tenantId: string;
  tenantName: string;
  run: RunWithReauth;
  onClose: () => void;
  onDone: (result: TenantStatusResult) => void;
}) {
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<AdminApiError | null>(null);

  useEffect(() => {
    if (open) {
      setReason("");
      setBusy(false);
      setError(null);
    }
  }, [open]);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const trimmed = reason.trim();
      const result = await run(() => adminApi.activateTenant(tenantId, trimmed ? { reason: trimmed } : {}));
      onDone(result);
    } catch (err) {
      if (!isAdminApiError(err, REAUTH_CANCELLED)) setError(toAdminApiError(err));
      setBusy(false);
    }
  }

  return (
    <Dialog
      open={open}
      onClose={onClose}
      busy={busy}
      title={`Reactivate ${tenantName}?`}
      description="Restores full platform service for this tenant."
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button type="submit" form="activate-tenant-form" loading={busy}>
            Reactivate tenant
          </Button>
        </>
      }
    >
      <form id="activate-tenant-form" className="flex flex-col gap-4" onSubmit={onSubmit}>
        <TextAreaField
          label="Reason (optional)"
          name="reason"
          maxLength={500}
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          hint="Recorded on the tenant's account. Leave blank to use the default note."
        />
        <ActionError error={error} />
      </form>
    </Dialog>
  );
}
