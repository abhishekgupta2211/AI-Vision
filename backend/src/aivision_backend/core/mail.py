"""Mail delivery. Development uses a file sink (.local/mail/*.eml); a real provider is a later, provider-dependent step.
The sink reports 'accepted' only; nothing here claims delivery."""
from __future__ import annotations

import time
from email.message import EmailMessage
from pathlib import Path


class FileMailer:
    def __init__(self, directory: Path) -> None:
        self.directory = directory

    async def send(self, to: str, subject: str, body: str) -> str:
        self.directory.mkdir(parents=True, exist_ok=True)
        msg = EmailMessage()
        msg["To"], msg["From"], msg["Subject"] = to, "Technobren AI Vision <no-reply@localhost>", subject
        msg.set_content(body)
        safe = "".join(c if c.isalnum() else "_" for c in to)[:60]
        path = self.directory / f"{time.time_ns()}-{safe}.eml"
        path.write_bytes(bytes(msg))
        return "accepted"


class MemoryMailer:
    """Test mailer: keeps messages in memory."""

    def __init__(self) -> None:
        self.sent: list[dict] = []

    async def send(self, to: str, subject: str, body: str) -> str:
        self.sent.append({"to": to, "subject": subject, "body": body})
        return "accepted"
