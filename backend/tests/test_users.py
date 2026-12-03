"""Company user management: list / invite / accept / re-role / re-scope / disable / remove, and the guards
(cannot_change_self, last_admin, duplicate invite). SAAS-B2 (user.read / user.manage)."""
from __future__ import annotations

import secrets
import uuid

import asyncpg
import pytest

from conftest import run
from helpers import PASSPHRASE, create_site, last_token, register_tenant


def _mk(client, **kw):
    """A fresh client with its own address, so per-IP limits are not shared across the suite."""
    return client(client_ip=f"10.{secrets.randbelow(250)}.{secrets.randbelow(250)}.{1 + secrets.randbelow(250)}", **kw)


def _invite(admin, email, role="viewer", scope="all", site_ids=None):
    body = {"email": email, "role_key": role, "scope_mode": scope}
    if site_ids is not None:
        body["site_ids"] = site_ids
    return run(admin.post("/api/v1/invitations", json=body))


def _accept(client, mailer, email, *, password=PASSPHRASE, display_name="Invitee"):
    token = last_token(mailer, email)
    invitee = _mk(client)
    look = run(invitee.post("/api/v1/auth/invitations/lookup", json={"token": token}))
    assert look.status_code == 200, look.text
    body = {"token": token}
    if look.json()["needs_account"]:
        body["password"], body["display_name"] = password, display_name
    acc = run(invitee.post("/api/v1/auth/invitations/accept", json=body))
    assert acc.status_code == 201, acc.text
    return invitee, acc.json(), look.json()


def test_list_shows_self(client, app_ctx):
    c, s = register_tenant(client, app_ctx["mailer"])
    items = run(c.get("/api/v1/users")).json()["items"]
    assert len(items) == 1
    me = items[0]
    assert me["is_self"] is True and me["role_key"] == "company_admin" and me["scope_mode"] == "all"
    assert me["status"] == "active" and me["membership_id"] == s["membership"]["id"]
    one = run(c.get(f"/api/v1/users/{me['membership_id']}"))
    assert one.status_code == 200 and one.json()["email"] == s["email"]


def test_invite_new_user_accepts_and_gets_account(client, app_ctx):
    c, s = register_tenant(client, app_ctx["mailer"], company="Acme")
    email = f"new-{secrets.token_hex(3)}@example.com"
    inv = _invite(c, email, role="security_operator")
    assert inv.status_code == 201, inv.text
    pend = run(c.get("/api/v1/invitations")).json()["items"]
    assert len(pend) == 1 and pend[0]["email"] == email and pend[0]["status"] == "pending"

    invitee, got, look = _accept(client, app_ctx["mailer"], email)
    assert look["needs_account"] is True and look["company_name"] == "Acme" and look["role_key"] == "security_operator"
    assert got["tenant_id"] == s["tenant"]["id"]
    sess = run(invitee.get("/api/v1/auth/session")).json()
    assert sess["tenant"]["id"] == s["tenant"]["id"] and sess["membership"]["role"] == "security_operator"

    members = run(c.get("/api/v1/users")).json()["items"]
    assert {m["email"] for m in members} == {s["email"], email}
    assert run(c.get("/api/v1/invitations")).json()["items"][0]["status"] == "accepted"


def test_invite_existing_user_reuses_account(client, app_ctx):
    a, sa = register_tenant(client, app_ctx["mailer"], company="Tenant A")
    _, sb = register_tenant(client, app_ctx["mailer"], company="Tenant B")  # sb["email"] already has an account
    inv = _invite(a, sb["email"], role="viewer")
    assert inv.status_code == 201, inv.text
    invitee, got, look = _accept(client, app_ctx["mailer"], sb["email"])
    assert look["needs_account"] is False  # existing user, no password asked
    sess = run(invitee.get("/api/v1/auth/session")).json()
    assert sess["tenant"]["id"] == sa["tenant"]["id"] and sess["membership"]["role"] == "viewer"
    assert sess["user"]["id"] == sb["user"]["id"]  # same user, a second tenant membership


def test_duplicate_invite_and_existing_member_conflict(client, app_ctx):
    c, _ = register_tenant(client, app_ctx["mailer"])
    email = f"dup-{secrets.token_hex(3)}@example.com"
    assert _invite(c, email).status_code == 201
    again = _invite(c, email)
    assert again.status_code == 409 and again.json()["code"] == "conflict"
    # once the invite is accepted, inviting the now-member is the same uniform conflict
    _accept(client, app_ctx["mailer"], email)
    member_again = _invite(c, email)
    assert member_again.status_code == 409 and member_again.json()["code"] == "conflict"


def test_role_and_scope_change(client, app_ctx):
    c, _ = register_tenant(client, app_ctx["mailer"])
    site = create_site(c, "Warehouse")
    email = f"scoped-{secrets.token_hex(3)}@example.com"
    _invite(c, email, role="viewer")
    invitee, got, _ = _accept(client, app_ctx["mailer"], email)
    mid = got["membership_id"]

    up = run(c.patch(f"/api/v1/users/{mid}", json={"role_key": "site_manager", "scope_mode": "sites", "site_ids": [site["id"]]}))
    assert up.status_code == 200, up.text
    assert up.json()["role_key"] == "site_manager" and up.json()["scope_mode"] == "sites" and up.json()["site_ids"] == [site["id"]]
    # the member now sees only that site
    msess = run(invitee.get("/api/v1/auth/session")).json()
    assert msess["membership"]["scope_mode"] == "sites" and msess["membership"]["site_ids"] == [site["id"]]
    assert [x["name"] for x in run(invitee.get("/api/v1/sites")).json()["items"]] == ["Warehouse"]

    back = run(c.patch(f"/api/v1/users/{mid}", json={"scope_mode": "all"}))
    assert back.status_code == 200 and back.json()["scope_mode"] == "all" and back.json()["site_ids"] == []

    bad = run(c.patch(f"/api/v1/users/{mid}", json={"scope_mode": "sites", "site_ids": [str(uuid.uuid4())]}))
    assert bad.status_code == 422 and bad.json()["code"] == "invalid_reference"
    empty = run(c.patch(f"/api/v1/users/{mid}", json={"scope_mode": "sites", "site_ids": []}))
    assert empty.status_code == 422


def test_disable_then_remove_stops_the_member(client, app_ctx):
    c, _ = register_tenant(client, app_ctx["mailer"])
    email = f"gone-{secrets.token_hex(3)}@example.com"
    _invite(c, email)
    invitee, got, _ = _accept(client, app_ctx["mailer"], email)
    mid = got["membership_id"]
    assert run(invitee.get("/api/v1/auth/session")).status_code == 200

    dis = run(c.patch(f"/api/v1/users/{mid}", json={"status": "disabled"}))
    assert dis.status_code == 200 and dis.json()["status"] == "disabled"
    # a disabled member's session no longer resolves
    assert run(invitee.get("/api/v1/auth/session")).status_code == 401

    rm = run(c.delete(f"/api/v1/users/{mid}"))
    assert rm.status_code == 204
    assert run(c.get(f"/api/v1/users/{mid}")).status_code == 404
    assert {m["email"] for m in run(c.get("/api/v1/users")).json()["items"]} == {run(c.get("/api/v1/auth/session")).json()["user"]["email"]}


def test_cannot_change_self(client, app_ctx):
    c, s = register_tenant(client, app_ctx["mailer"])
    mid = s["membership"]["id"]
    patch = run(c.patch(f"/api/v1/users/{mid}", json={"role_key": "viewer"}))
    assert patch.status_code == 403 and patch.json()["code"] == "cannot_change_self"
    rm = run(c.delete(f"/api/v1/users/{mid}"))
    assert rm.status_code == 403 and rm.json()["code"] == "cannot_change_self"
    # the membership is untouched
    assert run(c.get(f"/api/v1/users/{mid}")).json()["role_key"] == "company_admin"


def test_last_admin_guard_in_sql(client, app_ctx, admin_conn):
    """Via the API an admin can never remove the last admin (changing one's own membership is 403 cannot_change_self, and
    any other admin they could touch means there are at least two). The SQL guard is the defence-in-depth that makes
    removing or demoting the sole active admin impossible; it is exercised directly here."""
    _, s = register_tenant(client, app_ctx["mailer"])
    tenant = uuid.UUID(str(s["tenant"]["id"]))
    mid = uuid.UUID(str(s["membership"]["id"]))

    async def check():
        with pytest.raises(asyncpg.exceptions.RaiseError) as e1:
            await admin_conn.fetchval("SELECT authn.member_remove($1, $2)", tenant, mid)
        assert str(e1.value) == "last_admin"
        with pytest.raises(asyncpg.exceptions.RaiseError) as e2:
            await admin_conn.fetchval("SELECT authn.member_update($1, $2, 'viewer', 'all', $3::uuid[], 'active')", tenant, mid, [])
        assert str(e2.value) == "last_admin"
        # the sole admin is still there and still an admin
        assert await admin_conn.fetchval("SELECT role_key FROM identity.memberships WHERE tenant_id = $1 AND id = $2", tenant, mid) == "company_admin"
    run(check())


def test_revoke_and_resend_invitation(client, app_ctx):
    c, _ = register_tenant(client, app_ctx["mailer"])
    email = f"pend-{secrets.token_hex(3)}@example.com"
    inv = _invite(c, email).json()
    iid = inv["invitation_id"]

    resend = run(c.post(f"/api/v1/invitations/{iid}/resend"))
    assert resend.status_code == 200 and resend.json()["status"] == "sent"

    rv = run(c.delete(f"/api/v1/invitations/{iid}"))
    assert rv.status_code == 204
    assert run(c.get("/api/v1/invitations")).json()["items"][0]["status"] == "revoked"
    # a revoked invitation cannot be revoked or resent again
    assert run(c.delete(f"/api/v1/invitations/{iid}")).status_code == 409
    assert run(c.post(f"/api/v1/invitations/{iid}/resend")).status_code == 409
    # and its token no longer looks up
    token = last_token(app_ctx["mailer"], email)
    look = run(_mk(client).post("/api/v1/auth/invitations/lookup", json={"token": token}))
    assert look.status_code == 400 and look.json()["code"] == "token_invalid"


def test_accept_replay_and_bad_token(client, app_ctx):
    c, _ = register_tenant(client, app_ctx["mailer"])
    email = f"replay-{secrets.token_hex(3)}@example.com"
    _invite(c, email)
    token = last_token(app_ctx["mailer"], email)
    first = run(_mk(client).post("/api/v1/auth/invitations/accept",
                                 json={"token": token, "password": PASSPHRASE, "display_name": "R"}))
    assert first.status_code == 201
    replay = run(_mk(client).post("/api/v1/auth/invitations/accept",
                                  json={"token": token, "password": PASSPHRASE, "display_name": "R"}))
    assert replay.status_code == 409 and replay.json()["code"] == "already_used"
    bad = run(_mk(client).post("/api/v1/auth/invitations/lookup", json={"token": "z" * 43}))
    assert bad.status_code == 400 and bad.json()["code"] == "token_invalid"


def test_accept_rejects_email_in_password(client, app_ctx):
    c, _ = register_tenant(client, app_ctx["mailer"])
    email = f"weakpass-{secrets.token_hex(3)}@example.com"
    _invite(c, email)
    token = last_token(app_ctx["mailer"], email)
    local = email.split("@")[0]
    r = run(_mk(client).post("/api/v1/auth/invitations/accept",
                             json={"token": token, "password": f"{local}-{local}-1", "display_name": "W"}))
    assert r.status_code == 422 and r.json()["errors"][0]["field"] == "password"
