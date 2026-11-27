"""Backend test fixtures.

A throwaway database is created in the local development cluster for each test session, migrated from empty, and
dropped at the end. Async code runs on one session event loop (pytest-asyncio is not in the approved set).
"""
from __future__ import annotations

import asyncio
import secrets
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT / "contracts" / "src", ROOT / "backend" / "src", Path(__file__).parent):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from aivision_backend.db import devdb  # noqa: E402
from aivision_backend.db.migrate import migrate  # noqa: E402

LOOP = asyncio.new_event_loop()


def run(coro):
    return LOOP.run_until_complete(coro)


@pytest.fixture(scope="session")
def test_db():
    devdb.init()
    name = f"aiv_test_{secrets.token_hex(4)}"
    run(devdb.create_database(name))
    applied = run(migrate(devdb.dsn("app_migrator", name)))
    yield {"name": name, "applied": applied}
    run(devdb.drop_database(name))


@pytest.fixture(scope="session")
def app_ctx(test_db, tmp_path_factory):
    from aivision_backend.api.app import create_app
    from aivision_backend.core.config import load_settings
    from aivision_backend.core.db import Database
    from aivision_backend.core.mail import MemoryMailer

    settings = load_settings(env="test", db_api_dsn=devdb.dsn("app_api", test_db["name"]), mail_dir=tmp_path_factory.mktemp("mail"))
    database = Database(settings.db_api_dsn, max_size=6)
    run(database.open())
    mailer = MemoryMailer()
    app = create_app(settings, database=database, mailer=mailer)
    yield {"app": app, "db": database, "mailer": mailer, "settings": settings, "db_name": test_db["name"]}
    run(database.close())


@pytest.fixture()
def client(app_ctx):
    from asgi_client import Client

    def make(**kw):
        return Client(app_ctx["app"], **kw)
    return make


@pytest.fixture()
def admin_conn(app_ctx):
    """Superuser connection to the test database, for test setup only (bypasses RLS)."""
    import asyncpg

    conn = run(asyncpg.connect(host=devdb.HOST, port=devdb.PORT, user="aiv_admin", password=devdb.load_secrets()["aiv_admin"],
                               database=app_ctx["db_name"]))
    yield conn
    run(conn.close())
