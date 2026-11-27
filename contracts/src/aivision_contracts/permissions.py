"""Built-in roles and permission keys (blueprint section 3.1, D-029, D-031).

Levels: T tenant, S site, C camera. A permission key is noun.verb. The role seed in migration 0002 is generated from
ROLE_PERMISSIONS, and tests/test_contracts.py checks that the two stay identical.
"""
from __future__ import annotations

LEVEL: dict[str, str] = {
    "company.read": "T", "company.update": "T", "site.create": "T", "site.delete": "T", "user.read": "T", "user.manage": "T",
    "audit.read": "T", "support_ticket.create": "T",
    "site.read": "S", "site.update": "S", "edge.read": "S", "edge.pair": "S", "edge.manage": "S", "edge.revoke": "S",
    "recorder.read": "S", "recorder.manage": "S",
    "camera.read": "C", "camera.manage": "C", "live.view": "C", "event.read": "C", "event.ack": "C", "evidence.read": "C",
    "ai.read": "C", "ai.manage": "C", "notification.read": "C",
}

_VIEWER = {"company.read", "site.read", "camera.read", "live.view", "event.read", "notification.read"}
_OPERATOR = _VIEWER | {"support_ticket.create", "edge.read", "recorder.read", "ai.read", "event.ack", "evidence.read"}
_SITE_MANAGER = _OPERATOR | {"site.update", "edge.pair", "edge.manage", "edge.revoke", "recorder.manage", "camera.manage", "ai.manage"}
_COMPANY_ADMIN = _SITE_MANAGER | {"company.update", "site.create", "site.delete", "user.read", "user.manage", "audit.read"}

ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "company_admin": frozenset(_COMPANY_ADMIN),
    "site_manager": frozenset(_SITE_MANAGER),
    "security_operator": frozenset(_OPERATOR),
    "viewer": frozenset(_VIEWER),  # D-029: no evidence.read
}

SCOPE_MODES = ("all", "sites", "cameras")

# Operations that need a password re-check within REAUTH_WINDOW_S (D-078)
REAUTH_OPS = frozenset({"edge.revoke", "site.delete", "user.manage"})


def allowed(role: str, permission: str) -> bool:
    return permission in ROLE_PERMISSIONS.get(role, frozenset())
