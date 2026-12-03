"""Stable error codes for RFC 9457 problem responses (D-220). Clients branch on `code`, never on text."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ErrorSpec:
    status: int
    title: str


ERRORS: dict[str, ErrorSpec] = {
    "validation_failed": ErrorSpec(422, "The request is not valid."),
    "invalid_reference": ErrorSpec(422, "A referenced object does not exist."),
    "unauthenticated": ErrorSpec(401, "Sign in to continue."),
    "invalid_credentials": ErrorSpec(401, "The email or password is not correct."),
    "session_expired": ErrorSpec(401, "Your session has ended. Sign in again."),
    "reauth_required": ErrorSpec(403, "Confirm your password to continue."),
    "forbidden": ErrorSpec(403, "You do not have permission for this action."),
    "cannot_change_self": ErrorSpec(403, "You cannot change your own membership."),
    "last_admin": ErrorSpec(409, "This is the last company admin; assign another admin first."),
    "csrf_failed": ErrorSpec(403, "The request was rejected by the cross-site request check."),
    "not_found": ErrorSpec(404, "Not found."),
    "conflict": ErrorSpec(409, "The request conflicts with the current state."),
    "already_used": ErrorSpec(409, "This link or code was already used."),
    "token_invalid": ErrorSpec(400, "This link or code is not valid or has expired."),
    "pairing_code_invalid": ErrorSpec(400, "The pairing code is not valid or has expired."),
    "pairing_rejected": ErrorSpec(409, "The pairing was rejected."),
    "match_code_mismatch": ErrorSpec(422, "The confirmation code does not match the code on the edge device."),
    "device_revoked": ErrorSpec(401, "This edge device has been revoked."),
    "rate_limited": ErrorSpec(429, "Too many attempts. Wait and try again."),
    "payload_too_large": ErrorSpec(413, "The request body is too large."),
    "site_not_empty": ErrorSpec(409, "Remove the edge devices and recorders of this site first."),
    "ticket_invalid": ErrorSpec(403, "The media ticket is not valid."),
    "forwarding_off": ErrorSpec(409, "Live view needs forwarding to be switched on for this camera."),
    "recorder_owned_by_other_edge": ErrorSpec(409, "This recorder is served by another edge device."),
    "assignment_changed": ErrorSpec(409, "The camera is no longer assigned for analysis under this lease."),
    "internal_error": ErrorSpec(500, "Something went wrong. Try again."),
}


def spec(code: str) -> ErrorSpec:
    return ERRORS[code]
