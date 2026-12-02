"""Structured logging: JSON lines in <data dir>\\logs\\edge.jsonl (size-rotated) plus short human lines on stderr.

Every record passes through redaction (aivision_edge.redact) before it is written, both the message and every extra
field. Use log_event(logger, "event.name", level, **fields) for machine-readable events.
"""
from __future__ import annotations

import json
import logging
import logging.handlers
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from aivision_edge.redact import redact, redact_obj

LOGGER_NAME = "aivision.edge"
MAX_BYTES = 5 * 1024 * 1024  # disk safeguard: 4 files x 5 MiB at most
BACKUPS = 3
_STD_ATTRS = set(vars(logging.LogRecord("x", 0, "", 0, "", None, None))) | {"message", "asctime", "taskName"}


class JsonLineFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        doc = {"ts": datetime.fromtimestamp(record.created, timezone.utc).isoformat(timespec="milliseconds"),
               "level": record.levelname.lower(), "logger": record.name,
               "event": getattr(record, "event", None) or "log", "msg": record.getMessage()}
        for k, v in record.__dict__.items():
            if k not in _STD_ATTRS and k != "event" and not k.startswith("_"):
                doc[k] = v
        if record.exc_info:
            doc["exc"] = self.formatException(record.exc_info)
        return json.dumps(redact_obj(doc), default=str, ensure_ascii=False)


class ConsoleFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        t = time.strftime("%H:%M:%S", time.localtime(record.created))
        return redact(f"{t} {record.levelname:<7} {record.getMessage()}")


def setup(data_dir: Path | None, *, console_level: int = logging.INFO, file_level: int = logging.DEBUG) -> logging.Logger:
    """Configure the connector logger once per process (idempotent)."""
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(logging.DEBUG)
    logger.propagate = False
    for h in list(logger.handlers):
        logger.removeHandler(h)
        h.close()
    if data_dir is not None:
        log_dir = Path(data_dir) / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        fh = logging.handlers.RotatingFileHandler(log_dir / "edge.jsonl", maxBytes=MAX_BYTES, backupCount=BACKUPS, encoding="utf-8")
        fh.setLevel(file_level)
        fh.setFormatter(JsonLineFormatter())
        logger.addHandler(fh)
    ch = logging.StreamHandler(sys.stderr)
    ch.setLevel(console_level)
    ch.setFormatter(ConsoleFormatter())
    logger.addHandler(ch)
    return logger


def get(name: str | None = None) -> logging.Logger:
    return logging.getLogger(LOGGER_NAME if not name else f"{LOGGER_NAME}.{name}")


def log_event(logger: logging.Logger, event: str, msg: str = "", level: int = logging.INFO, **fields) -> None:
    logger.log(level, msg or event, extra={"event": event, **fields})


def flush() -> None:
    for h in logging.getLogger(LOGGER_NAME).handlers:
        try:
            h.flush()
        except Exception:  # noqa: BLE001
            pass
