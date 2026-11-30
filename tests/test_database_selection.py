import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from app.config import get_repository_mode
from app.db import mongo


@pytest.mark.parametrize(
    ("mode", "url", "expected"),
    [
        (None, None, "memory"),
        (None, "mongodb://localhost:27017/example", "mongodb"),
        ("auto", "mongodb+srv://example.invalid/example", "mongodb"),
        (None, "mysql://localhost/example", "mysql"),
        ("auto", "mysql+pymysql://localhost/example", "mysql"),
        ("memory", "mongodb://localhost/example", "memory"),
        ("mongo", None, "mongodb"),
        ("mysql", "sqlite+pysqlite:///:memory:", "mysql"),
    ],
)
def test_repository_selection(
    monkeypatch: pytest.MonkeyPatch, mode: str | None, url: str | None, expected: str
) -> None:
    monkeypatch.delenv("NETPULSE_REPOSITORY", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    if mode is not None:
        monkeypatch.setenv("NETPULSE_REPOSITORY", mode)
    if url is not None:
        monkeypatch.setenv("DATABASE_URL", url)

    assert get_repository_mode() == expected


@pytest.mark.parametrize(
    ("mode", "url"),
    [
        (None, "postgresql://user:secret@example/database"),
        (None, "sqlite:///:memory:"),
        ("mysql", "mongodb://user:secret@example/database"),
        ("mongodb", "mysql://user:secret@example/database"),
        ("invalid", None),
    ],
)
def test_invalid_or_conflicting_selection_does_not_expose_url(
    monkeypatch: pytest.MonkeyPatch, mode: str | None, url: str | None
) -> None:
    monkeypatch.delenv("NETPULSE_REPOSITORY", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    if mode:
        monkeypatch.setenv("NETPULSE_REPOSITORY", mode)
    if url:
        monkeypatch.setenv("DATABASE_URL", url)

    with pytest.raises(ValueError) as error:
        get_repository_mode()
    assert "secret" not in str(error.value)


@pytest.mark.parametrize(
    ("url", "expected_mode", "expected_sql_driver"),
    [
        ("mongodb://localhost:27017/example", "mongodb", "mysql+pymysql"),
        ("mysql://localhost/example", "mysql", "mysql+pymysql"),
        ("mysql+pymysql://localhost/example", "mysql", "mysql+pymysql"),
    ],
)
def test_database_url_works_on_fresh_application_import(
    url: str, expected_mode: str, expected_sql_driver: str
) -> None:
    env = os.environ.copy()
    env.pop("NETPULSE_REPOSITORY", None)
    env["DATABASE_URL"] = url
    script = (
        "from app.main import app; "
        "from app.db.session import engine; "
        f"assert app.state.mongodb_mode == {expected_mode == 'mongodb'}; "
        f"assert app.state.mysql_mode == {expected_mode == 'mysql'}; "
        f"assert engine.url.drivername == {expected_sql_driver!r}"
    )
    subprocess.run([sys.executable, "-c", script], env=env, check=True)


def test_mongodb_database_name_from_url_and_explicit_override(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeClient:
        def __getitem__(self, name: str) -> str:
            return name

        def get_default_database(self, default: str) -> str:
            return f"uri-or-{default}"

    monkeypatch.setattr(mongo, "get_mongo_client", lambda: FakeClient())
    monkeypatch.setattr(mongo, "MONGODB_DB_NAME", None)
    assert mongo.get_db() == "uri-or-netpulse_db"
    monkeypatch.setattr(mongo, "MONGODB_DB_NAME", "override")
    assert mongo.get_db() == "override"


def test_alembic_rejects_mongodb_url() -> None:
    env = os.environ.copy()
    env.pop("NETPULSE_REPOSITORY", None)
    env["DATABASE_URL"] = "mongodb://localhost:27017/example"
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "Alembic requires a MySQL DATABASE_URL" in result.stderr


def test_alembic_applies_migrations_to_configured_sql_database(tmp_path: Path) -> None:
    db_path = tmp_path / "migrations.sqlite"
    env = os.environ.copy()
    env["NETPULSE_REPOSITORY"] = "mysql"
    env["DATABASE_URL"] = f"sqlite+pysqlite:///{db_path}"
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    with sqlite3.connect(db_path) as db:
        tables = {
            row[0]
            for row in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        columns = {row[1] for row in db.execute("PRAGMA table_info(devices)")}
    assert {"devices", "alerts", "alembic_version"} <= tables
    assert "location" in columns
