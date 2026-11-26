# ADR 0003: Opaque browser sessions

- **Status:** Accepted
- **Date:** 2026-11-26
- **Source:** decision log entries below (the log is authoritative; this ADR records them for the repository history).

## Context and decision

- **D-077 Browser sessions** (P2): Opaque server session, cookies __Host-aiv_sid and __Host-aiv_adm, HTTPS only also in dev, header X-AIV-Request: 1, exact Origin check. ES256 JWT only for devices, leases and media tickets. Idle 12 h, absolute 14 d; admin 15 min / 12 h. identity.sessions.stage IN (mfa, full); platform.admin_sessions.stage IN (enroll, mfa, full), and enroll exists only from an activation or totp_reset token. *Why:* Immediate revocation. *Replaces:* A C1 insecure cookie path.
- **D-078 Step-up** (P2): sessions.reauth_at plus POST /auth/reauth (and admin /auth/reauth); window 10 min; 403 reauth_required; P2 core. Reauth requires TOTP or a recovery code when enrolled, else the password. Needed for: credentials, MFA disable ({code}), invitations create and resend, role, scope and access-group create, member change and delete, all exports, evidence delete, retention change, site delete, edge revoke and replacement, grant approval, billing confirm, closure, security policy. REAUTH_OPS is generated from x-reauth, and a test fails if any operation writing memberships, membership_* rows, role assignments or access-group members lacks it. *Why:* Limits a stolen session. *Replaces:* Closes frontend-C6; from secops-D6.
- **D-080 Session activity** (P2): SSE, keep-alive and stats posts never extend idle time; API calls and viewer renew do. Warning dialog 2 min before idle expiry. *Why:* Watched walls stay up, abandoned tabs expire. *Replaces:* from frontend-D16.
- **D-160 viewer_sessions nullability** (P4 schema, P10 use): stream_id and node_id may be NULL only when mode=playback, enforced by CHECK. *Why:* Recorded playback has neither. *Replaces:* Closes media-C7.

## Consequences

Enforced by the tests named in the decisions and the acceptance matrix. A change needs a superseding decision and a new ADR revision.
