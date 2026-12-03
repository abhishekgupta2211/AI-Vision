"""Tenant isolation and authorization for the company-user-management routes (ISO-01/06): tenant A's members and
invitations are invisible and untouchable to tenant B, and a role without user.read / user.manage is refused."""
from __future__ import annotations

import secrets
import uuid

from conftest import run
from helpers import PASSPHRASE, last_token, register_tenant


def _mk(client):
    return client(client_ip=f"10.{secrets.randbelow(250)}.{secrets.randbelow(250)}.{1 + secrets.randbelow(250)}")


def _invite(admin, email, role="viewer", scope="all"):
    return run(admin.post("/api/v1/invitations", json={"email": email, "role_key": role, "scope_mode": scope}))


def _accept(client, mailer, email):
    token = last_token(mailer, email)
    invitee = _mk(client)
    look = run(invitee.post("/api/v1/auth/invitations/lookup", json={"token": token})).json()
    body = {"token": token}
    if look["needs_account"]:
        body["password"], body["display_name"] = PASSPHRASE, "Invitee"
    acc = run(invitee.post("/api/v1/auth/invitations/accept", json=body))
    assert acc.status_code == 201, acc.text
    return invitee, acc.json()


def test_member_and_invitation_hidden_from_other_tenant(client, app_ctx):
    a, sa = register_tenant(client, app_ctx["mailer"], company="Tenant A")
    b, sb = register_tenant(client, app_ctx["mailer"], company="Tenant B")
    member_email = f"a-member-{secrets.token_hex(3)}@example.com"
    _invite(a, member_email)
    _, got = _accept(client, app_ctx["mailer"], member_email)
    mid = got["membership_id"]
    iid = _invite(a, f"a-pending-{secrets.token_hex(3)}@example.com").json()["invitation_id"]
    missing = str(uuid.uuid4())

    # B sees none of A's objects: a foreign id answers exactly like a missing one (404, identical body)
    foreign = run(b.get(f"/api/v1/users/{mid}"))
    unknown = run(b.get(f"/api/v1/users/{missing}"))
    assert foreign.status_code == unknown.status_code == 404 and foreign.body == unknown.body
    assert run(b.patch(f"/api/v1/users/{mid}", json={"status": "disabled"})).status_code == 404
    assert run(b.delete(f"/api/v1/users/{mid}")).status_code == 404
    assert run(b.delete(f"/api/v1/invitations/{iid}")).status_code == 404
    assert run(b.post(f"/api/v1/invitations/{iid}/resend")).status_code == 404

    b_users = run(b.get("/api/v1/users"))
    assert len(b_users.json()["items"]) == 1 and b_users.json()["items"][0]["is_self"] is True
    assert str(mid) not in b_users.text and member_email not in b_users.text
    b_invites = run(b.get("/api/v1/invitations"))
    assert b_invites.json()["items"] == [] and str(iid) not in b_invites.text

    # A still has both its member and its pending invitation unchanged
    assert {m["email"] for m in run(a.get("/api/v1/users")).json()["items"]} == {sa["email"], member_email}
    assert any(i["id"] == iid and i["status"] == "pending" for i in run(a.get("/api/v1/invitations")).json()["items"])


def test_non_admin_role_is_refused(client, app_ctx):
    a, _ = register_tenant(client, app_ctx["mailer"])
    email = f"viewer-{secrets.token_hex(3)}@example.com"
    _invite(a, email, role="viewer")
    viewer, got = _accept(client, app_ctx["mailer"], email)
    mid = got["membership_id"]

    reads = [run(viewer.get("/api/v1/users")), run(viewer.get(f"/api/v1/users/{mid}")), run(viewer.get("/api/v1/invitations"))]
    writes = [
        run(viewer.post("/api/v1/invitations", json={"email": "x@example.com", "role_key": "viewer", "scope_mode": "all"})),
        run(viewer.patch(f"/api/v1/users/{mid}", json={"status": "disabled"})),
        run(viewer.delete(f"/api/v1/users/{mid}")),
        run(viewer.delete(f"/api/v1/invitations/{uuid.uuid4()}")),
    ]
    assert all(r.status_code == 403 and r.json()["code"] == "forbidden" for r in reads + writes)
