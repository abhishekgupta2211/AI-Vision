// Shapes of the tenant API (/api/v1) as the backend returns them. Timestamps are ISO 8601 strings in UTC.

export type Uuid = string;

export interface Region {
  key: string;
  name: string;
  country: string;
}

export type RoleKey = "company_admin" | "site_manager" | "security_operator" | "viewer";

export interface Session {
  user: { id: Uuid; email: string; display_name: string };
  tenant: { id: Uuid; name: string; ref: string; status: string };
  membership: { id: Uuid; role: RoleKey | string; scope_mode: string; site_ids: Uuid[] | null };
  permissions: string[];
  reauth_at: string | null;
}

export interface Company {
  company: { id: Uuid; name: string; created_at: string };
  tenant: {
    id: Uuid;
    ref: string;
    name: string;
    country: string;
    home_region: string;
    status: string;
    service_profile: string;
  };
}

export interface Site {
  id: Uuid;
  company_id: Uuid;
  name: string;
  country: string;
  timezone: string;
  address: string | null;
  created_at: string;
  updated_at: string;
}

export interface SiteListItem extends Site {
  edge_count: number;
  camera_count: number;
}

export interface SiteInput {
  name: string;
  country: string;
  timezone: string;
  address?: string | null;
}

export interface PairingCode {
  pairing_id: Uuid;
  code: string;
  expires_at: string;
}

export type PairingStatus = "pending" | "claimed";

export interface Pairing {
  id: Uuid;
  site_id: Uuid;
  status: PairingStatus;
  device_name: string | null;
  device_hostname: string | null;
  device_version: string | null;
  created_at: string;
  expires_at: string;
  claimed_at: string | null;
  confirmed_at: string | null;
  device_id: Uuid | null;
  confirm_failures: number;
}

export type EdgeConnection = "online" | "offline" | "revoked";

export interface Edge {
  id: Uuid;
  site_id: Uuid;
  name: string;
  status: "active" | "revoked";
  connection: EdgeConnection;
  hostname: string | null;
  version: string | null;
  created_at: string;
  last_seen_at: string | null;
  revoked_at: string | null;
  revoked_reason: string | null;
}

export interface Recorder {
  id: Uuid;
  site_id: Uuid;
  edge_device_id: Uuid | null;
  name: string;
  device_uid: string;
  adapter_key: string;
  vendor: string | null;
  model: string | null;
  firmware: string | null;
  host: string;
  port: number;
  status: string;
  last_seen_at: string | null;
  created_at: string;
}

export interface Camera {
  id: Uuid;
  site_id: Uuid;
  recorder_id: Uuid;
  channel_key: string;
  name: string;
  input_kind: string;
  forwarding_enabled: boolean;
  status: string;
  codec: string | null;
  width: number | null;
  height: number | null;
  fps: number | null;
  profile: string;
  last_seen_at: string | null;
  created_at: string;
}

export interface CameraListItem extends Camera {
  recorder_name: string;
}

export interface RecorderDetail extends Recorder {
  channels: Camera[];
}

export interface CameraPatch {
  name?: string;
  forwarding_enabled?: boolean;
}

export interface ViewerSession {
  viewer_session_id: Uuid;
  whep_url: string;
  token: string;
  expires_at: string;
}

export interface Items<T> {
  items: T[];
}

// ------------------------------------------------------------------------------------------------ team (users)

/** How broadly a membership or invitation can see the tenant: every site, or a named set of sites. */
export type ScopeMode = "all" | "sites";
export type MemberStatus = "active" | "disabled";

/** A person's membership in the signed-in tenant. `is_self` marks the viewer's own row (it has no actions). */
export interface Member {
  membership_id: Uuid;
  user_id: Uuid;
  email: string;
  display_name: string;
  role_key: RoleKey;
  scope_mode: ScopeMode;
  site_ids: Uuid[];
  status: MemberStatus;
  is_self: boolean;
  last_seen_at: string | null;
}

export type InvitationStatus = "pending" | "accepted" | "revoked" | "expired";

export interface Invitation {
  id: Uuid;
  email: string;
  role_key: RoleKey;
  scope_mode: ScopeMode;
  site_ids: Uuid[];
  status: InvitationStatus;
  invited_by: string | null;
  created_at: string;
  expires_at: string;
}

/** Fields a company admin may change on a membership. Omitted fields are left as they are. */
export interface MemberPatch {
  role_key?: RoleKey;
  scope_mode?: ScopeMode;
  site_ids?: Uuid[];
  status?: MemberStatus;
}

export interface InvitationInput {
  email: string;
  role_key: RoleKey;
  scope_mode: ScopeMode;
  site_ids?: Uuid[];
}

/** What the public accept-invite page learns about a token before the person joins. */
export interface InvitationLookup {
  email: string;
  company_name: string;
  role_key: RoleKey;
  /** True when the invitee has no account yet and must set a name and password to join. */
  needs_account: boolean;
}

export interface AcceptInvitationInput {
  token: string;
  password?: string;
  display_name?: string;
}

export interface AcceptInvitationResult {
  tenant_id: Uuid;
  membership_id: Uuid;
}

// ------------------------------------------------------------------------------------------------ AI and events

export type AiModuleKey = "person_detection" | "restricted_zone_intrusion";

/** A zone point: [x, y] as fractions (0..1) of the coded frame, origin top-left. */
export type ZonePoint = [number, number];

export interface AiConfig {
  enabled: boolean;
  module_key: AiModuleKey;
  /** 0.1..0.95 */
  confidence: number;
  min_duration_ms: number;
  cooldown_s: number;
  zone: ZonePoint[] | null;
  /** 0 when the camera has never been configured. */
  config_version: number;
  updated_at: string | null;
}

export type AiConfigInput = Omit<AiConfig, "config_version" | "updated_at">;

export type EventStatus = "open" | "acknowledged" | "resolved";

export interface AiEvent {
  id: Uuid;
  site_id: Uuid;
  camera_id: Uuid;
  camera_name: string;
  type: string;
  severity: string;
  status: EventStatus;
  occurred_at: string;
  peak_confidence: number | null;
  model_sha256: string;
  config_version: number;
  details: Record<string, unknown> | null;
  acknowledged_at: string | null;
  resolved_at: string | null;
  created_at: string;
  has_snapshot: boolean;
}

export interface EventTransition {
  id: Uuid;
  status: EventStatus;
}

export interface AppNotification {
  id: Uuid;
  site_id: Uuid;
  camera_id: Uuid | null;
  event_id: Uuid | null;
  title: string;
  body: string;
  created_at: string;
  read: boolean;
}

export interface NotificationList {
  items: AppNotification[];
  unread: number;
}
