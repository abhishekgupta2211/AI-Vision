"use client";

import { type FormEvent, useEffect, useState } from "react";
import { isCancelled, useReauth } from "@/components/reauth";
import {
  Alert,
  Badge,
  Button,
  Card,
  Dialog,
  EmptyState,
  ErrorState,
  LoadingState,
  PageHeader,
  SelectField,
  TextField,
} from "@/components/ui";
import { type ApiError, api, toApiError } from "@/lib/api";
import { formatRelative, plural, ROLE_LABELS } from "@/lib/format";
import { useSession } from "@/lib/session";
import type { Invitation, Items, Member, MemberStatus, RoleKey, ScopeMode, SiteListItem } from "@/lib/types";
import { type ApiData, useApiData } from "@/lib/use-api";

const ROLE_OPTIONS: { key: RoleKey; description: string }[] = [
  { key: "company_admin", description: "Full access, including the team and account settings." },
  { key: "site_manager", description: "Manage sites, edge devices, recorders and cameras." },
  { key: "security_operator", description: "Watch live video and act on events." },
  { key: "viewer", description: "Watch live video and see events only." },
];

function roleLabel(role: RoleKey): string {
  return ROLE_LABELS[role] ?? role;
}

/** A clear sentence for the guard errors the team API can return; anything else keeps the server's own message. */
function friendlyError(error: ApiError): string {
  switch (error.code) {
    case "conflict":
      return "That email address is already a team member or has a pending invitation.";
    case "last_admin":
      return "This is the last company admin. Make someone else an admin before you change or remove them.";
    case "cannot_change_self":
      return "You cannot change or remove your own membership. Ask another company admin.";
    default:
      return error.userMessage;
  }
}

/** Server error for an action (not a field) as an Alert, with the request id for support. */
function ActionError({ error }: { error: ApiError | null | undefined }) {
  if (!error || error.fieldErrors.length > 0) return null;
  return (
    <Alert tone="error">
      {friendlyError(error)}
      {error.requestId ? <span className="mt-1 block text-xs opacity-70">Request {error.requestId}</span> : null}
    </Alert>
  );
}

function RolePicker({ value, onChange }: { value: RoleKey; onChange: (role: RoleKey) => void }) {
  return (
    <SelectField label="Role" name="role_key" value={value} onChange={(e) => onChange(e.target.value as RoleKey)}>
      {ROLE_OPTIONS.map((r) => (
        <option key={r.key} value={r.key}>
          {roleLabel(r.key)} — {r.description}
        </option>
      ))}
    </SelectField>
  );
}

/** Radio for "all sites" vs "specific sites", with a checkbox list of sites for the second. */
function ScopeFields({
  scopeMode,
  onScopeMode,
  siteIds,
  onSiteIds,
  sites,
}: {
  scopeMode: ScopeMode;
  onScopeMode: (mode: ScopeMode) => void;
  siteIds: string[];
  onSiteIds: (ids: string[]) => void;
  sites: ApiData<Items<SiteListItem>>;
}) {
  const items = sites.data?.items ?? [];
  const selected = new Set(siteIds);
  const toggle = (siteId: string) => {
    const next = new Set(selected);
    if (next.has(siteId)) next.delete(siteId);
    else next.add(siteId);
    onSiteIds([...next]);
  };

  return (
    <fieldset className="flex flex-col gap-2">
      <legend className="mb-0.5 text-sm font-medium text-ink">Access</legend>
      <label className="flex items-start gap-2.5">
        <input
          type="radio"
          name="scope_mode"
          className="mt-0.5 size-4 accent-brand-600"
          checked={scopeMode === "all"}
          onChange={() => onScopeMode("all")}
        />
        <span>
          <span className="block text-sm font-medium text-ink">All sites</span>
          <span className="block text-xs text-ink/60">Can see every current and future site.</span>
        </span>
      </label>
      <label className="flex items-start gap-2.5">
        <input
          type="radio"
          name="scope_mode"
          className="mt-0.5 size-4 accent-brand-600"
          checked={scopeMode === "sites"}
          onChange={() => onScopeMode("sites")}
        />
        <span>
          <span className="block text-sm font-medium text-ink">Specific sites</span>
          <span className="block text-xs text-ink/60">Can see only the sites you choose.</span>
        </span>
      </label>
      {scopeMode === "sites" ? (
        sites.loading ? (
          <p className="px-1 text-sm text-ink/60">Loading sites…</p>
        ) : sites.error && !sites.data ? (
          <p className="px-1 text-sm text-red-700">
            Sites could not be loaded.{" "}
            <button type="button" className="font-medium underline" onClick={sites.reload}>
              Try again
            </button>
          </p>
        ) : items.length === 0 ? (
          <p className="px-1 text-sm text-ink/60">You have no sites yet. Add a site first.</p>
        ) : (
          <ul className="max-h-48 overflow-y-auto rounded-md border border-line p-1.5">
            {items.map((site) => (
              <li key={site.id}>
                <label className="flex items-center gap-2.5 rounded px-1.5 py-1.5 text-sm hover:bg-neutral-50">
                  <input
                    type="checkbox"
                    className="size-4 accent-brand-600"
                    checked={selected.has(site.id)}
                    onChange={() => toggle(site.id)}
                  />
                  <span className="min-w-0 truncate text-ink">{site.name}</span>
                </label>
              </li>
            ))}
          </ul>
        )
      ) : null}
    </fieldset>
  );
}

function InviteMemberDialog({
  open,
  sites,
  onClose,
  onDone,
}: {
  open: boolean;
  sites: ApiData<Items<SiteListItem>>;
  onClose: () => void;
  onDone: (email: string) => void;
}) {
  const { withReauth } = useReauth();
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<RoleKey>("viewer");
  const [scopeMode, setScopeMode] = useState<ScopeMode>("all");
  const [siteIds, setSiteIds] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  useEffect(() => {
    if (!open) return;
    setEmail("");
    setRole("viewer");
    setScopeMode("all");
    setSiteIds([]);
    setBusy(false);
    setError(null);
  }, [open]);

  const scopeInvalid = scopeMode === "sites" && siteIds.length === 0;

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (scopeInvalid) return;
    setBusy(true);
    setError(null);
    try {
      await withReauth(() =>
        api.createInvitation({
          email: email.trim(),
          role_key: role,
          scope_mode: scopeMode,
          site_ids: scopeMode === "sites" ? siteIds : undefined,
        }),
      );
      onDone(email.trim());
    } catch (err) {
      if (!isCancelled(err)) setError(toApiError(err));
      setBusy(false);
    }
  }

  return (
    <Dialog
      open={open}
      onClose={onClose}
      busy={busy}
      title="Invite member"
      description="We email them a link to join your team. They choose a password when they accept."
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button type="submit" form="invite-member-form" loading={busy} disabled={!email.trim() || scopeInvalid}>
            Send invitation
          </Button>
        </>
      }
    >
      <form id="invite-member-form" className="flex flex-col gap-4" onSubmit={onSubmit}>
        <TextField
          label="Email address"
          type="email"
          name="email"
          autoComplete="off"
          required
          maxLength={254}
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          error={error?.fieldError("email")}
        />
        <RolePicker value={role} onChange={setRole} />
        <ScopeFields
          scopeMode={scopeMode}
          onScopeMode={setScopeMode}
          siteIds={siteIds}
          onSiteIds={setSiteIds}
          sites={sites}
        />
        <ActionError error={error} />
      </form>
    </Dialog>
  );
}

function ChangeRoleDialog({
  member,
  onClose,
  onDone,
}: {
  member: Member | null;
  onClose: () => void;
  onDone: (member: Member) => void;
}) {
  const { withReauth } = useReauth();
  const [role, setRole] = useState<RoleKey>("viewer");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  useEffect(() => {
    if (member) {
      setRole(member.role_key);
      setBusy(false);
      setError(null);
    }
  }, [member]);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!member) return;
    setBusy(true);
    setError(null);
    try {
      await withReauth(() => api.updateUser(member.membership_id, { role_key: role }));
      onDone(member);
    } catch (err) {
      if (!isCancelled(err)) setError(toApiError(err));
      setBusy(false);
    }
  }

  return (
    <Dialog
      open={member !== null}
      onClose={onClose}
      busy={busy}
      title="Change role"
      description={member ? `Set the role for ${member.display_name || member.email}.` : undefined}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button type="submit" form="change-role-form" loading={busy} disabled={!member || role === member.role_key}>
            Save role
          </Button>
        </>
      }
    >
      <form id="change-role-form" className="flex flex-col gap-4" onSubmit={onSubmit}>
        <RolePicker value={role} onChange={setRole} />
        <ActionError error={error} />
      </form>
    </Dialog>
  );
}

function ChangeAccessDialog({
  member,
  sites,
  onClose,
  onDone,
}: {
  member: Member | null;
  sites: ApiData<Items<SiteListItem>>;
  onClose: () => void;
  onDone: (member: Member) => void;
}) {
  const { withReauth } = useReauth();
  const [scopeMode, setScopeMode] = useState<ScopeMode>("all");
  const [siteIds, setSiteIds] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  useEffect(() => {
    if (member) {
      setScopeMode(member.scope_mode);
      setSiteIds(member.site_ids);
      setBusy(false);
      setError(null);
    }
  }, [member]);

  const scopeInvalid = scopeMode === "sites" && siteIds.length === 0;

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!member || scopeInvalid) return;
    setBusy(true);
    setError(null);
    try {
      await withReauth(() =>
        api.updateUser(member.membership_id, {
          scope_mode: scopeMode,
          site_ids: scopeMode === "sites" ? siteIds : [],
        }),
      );
      onDone(member);
    } catch (err) {
      if (!isCancelled(err)) setError(toApiError(err));
      setBusy(false);
    }
  }

  return (
    <Dialog
      open={member !== null}
      onClose={onClose}
      busy={busy}
      title="Site access"
      description={member ? `Choose which sites ${member.display_name || member.email} can see.` : undefined}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button type="submit" form="change-access-form" loading={busy} disabled={scopeInvalid}>
            Save access
          </Button>
        </>
      }
    >
      <form id="change-access-form" className="flex flex-col gap-4" onSubmit={onSubmit}>
        <ScopeFields
          scopeMode={scopeMode}
          onScopeMode={setScopeMode}
          siteIds={siteIds}
          onSiteIds={setSiteIds}
          sites={sites}
        />
        <ActionError error={error} />
      </form>
    </Dialog>
  );
}

function ToggleStatusDialog({
  member,
  onClose,
  onDone,
}: {
  member: Member | null;
  onClose: () => void;
  onDone: (member: Member, status: MemberStatus) => void;
}) {
  const { withReauth } = useReauth();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  useEffect(() => {
    if (member) {
      setBusy(false);
      setError(null);
    }
  }, [member]);

  const disabling = member?.status === "active";
  const next: MemberStatus = disabling ? "disabled" : "active";
  const name = member ? member.display_name || member.email : "";

  async function onConfirm() {
    if (!member) return;
    setBusy(true);
    setError(null);
    try {
      await withReauth(() => api.updateUser(member.membership_id, { status: next }));
      onDone(member, next);
    } catch (err) {
      if (!isCancelled(err)) setError(toApiError(err));
      setBusy(false);
    }
  }

  return (
    <Dialog
      open={member !== null}
      onClose={onClose}
      busy={busy}
      title={disabling ? `Disable ${name}?` : `Enable ${name}?`}
      description={
        disabling
          ? "They are signed out at once and cannot sign in until you enable them again."
          : "They can sign in again and regain their access."
      }
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button variant={disabling ? "danger" : "primary"} onClick={onConfirm} loading={busy}>
            {disabling ? "Disable member" : "Enable member"}
          </Button>
        </>
      }
    >
      <ActionError error={error} />
    </Dialog>
  );
}

function RemoveMemberDialog({
  member,
  onClose,
  onDone,
}: {
  member: Member | null;
  onClose: () => void;
  onDone: (member: Member) => void;
}) {
  const { withReauth } = useReauth();
  const { session } = useSession();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  useEffect(() => {
    if (member) {
      setBusy(false);
      setError(null);
    }
  }, [member]);

  const name = member ? member.display_name || member.email : "";

  async function onConfirm() {
    if (!member) return;
    setBusy(true);
    setError(null);
    try {
      await withReauth(() => api.removeUser(member.membership_id));
      onDone(member);
    } catch (err) {
      if (!isCancelled(err)) setError(toApiError(err));
      setBusy(false);
    }
  }

  return (
    <Dialog
      open={member !== null}
      onClose={onClose}
      busy={busy}
      title={`Remove ${name}?`}
      description={`They lose access to ${session.tenant.name} immediately. This cannot be undone.`}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button variant="danger" onClick={onConfirm} loading={busy}>
            Remove member
          </Button>
        </>
      }
    >
      <ActionError error={error} />
    </Dialog>
  );
}

function RevokeInvitationDialog({
  invitation,
  onClose,
  onDone,
}: {
  invitation: Invitation | null;
  onClose: () => void;
  onDone: (invitation: Invitation) => void;
}) {
  const { withReauth } = useReauth();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  useEffect(() => {
    if (invitation) {
      setBusy(false);
      setError(null);
    }
  }, [invitation]);

  async function onConfirm() {
    if (!invitation) return;
    setBusy(true);
    setError(null);
    try {
      await withReauth(() => api.revokeInvitation(invitation.id));
      onDone(invitation);
    } catch (err) {
      if (!isCancelled(err)) setError(toApiError(err));
      setBusy(false);
    }
  }

  return (
    <Dialog
      open={invitation !== null}
      onClose={onClose}
      busy={busy}
      title={invitation ? `Revoke invitation to ${invitation.email}?` : "Revoke invitation"}
      description="The link stops working. You can invite them again later."
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button variant="danger" onClick={onConfirm} loading={busy}>
            Revoke invitation
          </Button>
        </>
      }
    >
      <ActionError error={error} />
    </Dialog>
  );
}

function MemberActions({
  member,
  onRole,
  onAccess,
  onStatus,
  onRemove,
}: {
  member: Member;
  onRole: (m: Member) => void;
  onAccess: (m: Member) => void;
  onStatus: (m: Member) => void;
  onRemove: (m: Member) => void;
}) {
  const name = member.display_name || member.email;
  return (
    <div className="flex flex-wrap justify-end gap-1">
      <Button variant="ghost" size="sm" onClick={() => onRole(member)} aria-label={`Change role for ${name}`}>
        Change role
      </Button>
      <Button variant="ghost" size="sm" onClick={() => onAccess(member)} aria-label={`Change site access for ${name}`}>
        Access
      </Button>
      <Button
        variant="ghost"
        size="sm"
        onClick={() => onStatus(member)}
        aria-label={`${member.status === "active" ? "Disable" : "Enable"} ${name}`}
      >
        {member.status === "active" ? "Disable" : "Enable"}
      </Button>
      <Button
        variant="ghost"
        size="sm"
        className="text-red-700 hover:bg-red-50"
        onClick={() => onRemove(member)}
        aria-label={`Remove ${name}`}
      >
        Remove
      </Button>
    </div>
  );
}

function StatusBadge({ status }: { status: MemberStatus }) {
  return status === "active" ? <Badge tone="green">Active</Badge> : <Badge tone="gray">Disabled</Badge>;
}

function accessLabel(member: Member | Invitation): string {
  return member.scope_mode === "all" ? "All sites" : plural(member.site_ids.length, "site");
}

export function UsersList() {
  const { can } = useSession();
  const { withReauth } = useReauth();
  const members = useApiData("users", (s) => api.listUsers(s));
  const invites = useApiData("invitations", (s) => api.listInvitations(s));
  const sites = useApiData("sites", (s) => api.listSites(s));

  const [inviting, setInviting] = useState(false);
  const [changingRole, setChangingRole] = useState<Member | null>(null);
  const [changingAccess, setChangingAccess] = useState<Member | null>(null);
  const [togglingStatus, setTogglingStatus] = useState<Member | null>(null);
  const [removing, setRemoving] = useState<Member | null>(null);
  const [revoking, setRevoking] = useState<Invitation | null>(null);
  const [resendingId, setResendingId] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [actionError, setActionError] = useState<ApiError | null>(null);

  const canManage = can("user.manage");
  const memberItems = members.data?.items ?? [];
  const pendingInvites = (invites.data?.items ?? []).filter((i) => i.status === "pending");

  function resetFeedback() {
    setNotice(null);
    setActionError(null);
  }

  async function resend(invitation: Invitation) {
    resetFeedback();
    setResendingId(invitation.id);
    try {
      await withReauth(() => api.resendInvitation(invitation.id));
      setNotice(`Invitation to ${invitation.email} resent.`);
      invites.reload();
    } catch (err) {
      if (!isCancelled(err)) setActionError(toApiError(err));
    } finally {
      setResendingId(null);
    }
  }

  return (
    <>
      <PageHeader
        title="Team"
        description="The people who can sign in to your account, their role, and which of your cameras they can see."
        actions={
          canManage ? (
            <Button
              onClick={() => {
                resetFeedback();
                setInviting(true);
              }}
            >
              Invite member
            </Button>
          ) : null
        }
      />

      {notice ? (
        <Alert tone="success" className="mb-4">
          {notice}
        </Alert>
      ) : null}
      {actionError ? (
        <div className="mb-4">
          <ActionError error={actionError} />
        </div>
      ) : null}

      <Card title="Members" className="mb-6" padded={false}>
        {members.loading ? (
          <LoadingState label="Loading team…" />
        ) : members.error && !members.data ? (
          <ErrorState error={members.error} onRetry={members.reload} />
        ) : memberItems.length === 0 ? (
          <EmptyState title="No members yet" description="Invite a colleague to give them access to your cameras." />
        ) : (
          <>
            {/* Table on tablets and up */}
            <div className="hidden overflow-x-auto md:block">
              <table className="w-full min-w-[44rem] text-left text-sm">
                <caption className="sr-only">Team members</caption>
                <thead className="border-b border-line bg-neutral-50 text-xs tracking-wide text-ink/60 uppercase">
                  <tr>
                    <th scope="col" className="px-4 py-2.5 font-medium">
                      Name
                    </th>
                    <th scope="col" className="px-4 py-2.5 font-medium">
                      Role
                    </th>
                    <th scope="col" className="px-4 py-2.5 font-medium">
                      Access
                    </th>
                    <th scope="col" className="px-4 py-2.5 font-medium">
                      Status
                    </th>
                    <th scope="col" className="px-4 py-2.5 text-right font-medium">
                      <span className="sr-only">Actions</span>
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {memberItems.map((member) => (
                    <tr key={member.membership_id} data-testid="member-row" className="hover:bg-neutral-50/60">
                      <td className="px-4 py-3">
                        <div className="flex items-center gap-2">
                          <span className="font-medium text-ink">{member.display_name || member.email}</span>
                          {member.is_self ? <Badge tone="blue">You</Badge> : null}
                        </div>
                        <p className="text-xs text-ink/60">{member.email}</p>
                      </td>
                      <td className="px-4 py-3 text-ink/80">{roleLabel(member.role_key)}</td>
                      <td className="px-4 py-3 text-ink/80">{accessLabel(member)}</td>
                      <td className="px-4 py-3">
                        <StatusBadge status={member.status} />
                      </td>
                      <td className="px-4 py-3">
                        {canManage && !member.is_self ? (
                          <MemberActions
                            member={member}
                            onRole={(m) => {
                              resetFeedback();
                              setChangingRole(m);
                            }}
                            onAccess={(m) => {
                              resetFeedback();
                              setChangingAccess(m);
                            }}
                            onStatus={(m) => {
                              resetFeedback();
                              setTogglingStatus(m);
                            }}
                            onRemove={(m) => {
                              resetFeedback();
                              setRemoving(m);
                            }}
                          />
                        ) : (
                          <span className="sr-only">No actions</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {/* Cards on phones */}
            <ul className="divide-y divide-line md:hidden">
              {memberItems.map((member) => (
                <li key={member.membership_id} data-testid="member-card" className="flex flex-col gap-2 px-4 py-3">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="truncate font-medium text-ink">{member.display_name || member.email}</span>
                        {member.is_self ? <Badge tone="blue">You</Badge> : null}
                      </div>
                      <p className="truncate text-xs text-ink/60">{member.email}</p>
                    </div>
                    <StatusBadge status={member.status} />
                  </div>
                  <dl className="flex flex-wrap gap-x-6 gap-y-1 text-sm text-ink/80">
                    <div className="flex gap-1.5">
                      <dt className="text-ink/50">Role</dt>
                      <dd>{roleLabel(member.role_key)}</dd>
                    </div>
                    <div className="flex gap-1.5">
                      <dt className="text-ink/50">Access</dt>
                      <dd>{accessLabel(member)}</dd>
                    </div>
                  </dl>
                  {canManage && !member.is_self ? (
                    <MemberActions
                      member={member}
                      onRole={(m) => {
                        resetFeedback();
                        setChangingRole(m);
                      }}
                      onAccess={(m) => {
                        resetFeedback();
                        setChangingAccess(m);
                      }}
                      onStatus={(m) => {
                        resetFeedback();
                        setTogglingStatus(m);
                      }}
                      onRemove={(m) => {
                        resetFeedback();
                        setRemoving(m);
                      }}
                    />
                  ) : null}
                </li>
              ))}
            </ul>
          </>
        )}
      </Card>

      <Card title="Pending invitations" padded={false}>
        {invites.loading ? (
          <LoadingState label="Loading invitations…" />
        ) : invites.error && !invites.data ? (
          <ErrorState error={invites.error} onRetry={invites.reload} />
        ) : pendingInvites.length === 0 ? (
          <EmptyState title="No pending invitations" description="People you invite appear here until they join." />
        ) : (
          <ul className="divide-y divide-line">
            {pendingInvites.map((invitation) => (
              <li
                key={invitation.id}
                data-testid="invitation-row"
                className="flex flex-col gap-3 px-4 py-3 sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="min-w-0">
                  <p className="truncate font-medium text-ink">{invitation.email}</p>
                  <p className="text-xs text-ink/60">
                    {roleLabel(invitation.role_key)} · {accessLabel(invitation)} · Invited{" "}
                    {formatRelative(invitation.created_at)}
                  </p>
                </div>
                {canManage ? (
                  <div className="flex flex-wrap gap-1">
                    <Button
                      variant="ghost"
                      size="sm"
                      loading={resendingId === invitation.id}
                      disabled={resendingId !== null}
                      onClick={() => resend(invitation)}
                      aria-label={`Resend invitation to ${invitation.email}`}
                    >
                      Resend
                    </Button>
                    <Button
                      variant="ghost"
                      size="sm"
                      className="text-red-700 hover:bg-red-50"
                      onClick={() => {
                        resetFeedback();
                        setRevoking(invitation);
                      }}
                      aria-label={`Revoke invitation to ${invitation.email}`}
                    >
                      Revoke
                    </Button>
                  </div>
                ) : null}
              </li>
            ))}
          </ul>
        )}
      </Card>

      <InviteMemberDialog
        open={inviting}
        sites={sites}
        onClose={() => setInviting(false)}
        onDone={(email) => {
          setInviting(false);
          setNotice(`Invitation sent to ${email}.`);
          invites.reload();
        }}
      />
      <ChangeRoleDialog
        member={changingRole}
        onClose={() => setChangingRole(null)}
        onDone={(member) => {
          setChangingRole(null);
          setNotice(`Role updated for ${member.display_name || member.email}.`);
          members.reload();
        }}
      />
      <ChangeAccessDialog
        member={changingAccess}
        sites={sites}
        onClose={() => setChangingAccess(null)}
        onDone={(member) => {
          setChangingAccess(null);
          setNotice(`Site access updated for ${member.display_name || member.email}.`);
          members.reload();
        }}
      />
      <ToggleStatusDialog
        member={togglingStatus}
        onClose={() => setTogglingStatus(null)}
        onDone={(member, status) => {
          setTogglingStatus(null);
          setNotice(`${member.display_name || member.email} is now ${status === "active" ? "enabled" : "disabled"}.`);
          members.reload();
        }}
      />
      <RemoveMemberDialog
        member={removing}
        onClose={() => setRemoving(null)}
        onDone={(member) => {
          setRemoving(null);
          setNotice(`${member.display_name || member.email} was removed.`);
          members.reload();
        }}
      />
      <RevokeInvitationDialog
        invitation={revoking}
        onClose={() => setRevoking(null)}
        onDone={(invitation) => {
          setRevoking(null);
          setNotice(`Invitation to ${invitation.email} revoked.`);
          invites.reload();
        }}
      />
    </>
  );
}
