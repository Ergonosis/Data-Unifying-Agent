"""Tests for concurrency-safe startup migrations with pg_advisory_lock."""

from unittest.mock import MagicMock

import pytest
from flask import Flask
from sqlalchemy.exc import OperationalError

from src.api import startup_migrate


def _reset_state() -> None:
    startup_migrate._migrations_applied = False  # pyright: ignore[reportPrivateUsage]


def test_skips_when_not_postgresql(monkeypatch: pytest.MonkeyPatch) -> None:
    _reset_state()
    app = Flask(__name__)
    fake_db = MagicMock()
    fake_db.engine.dialect.name = 'sqlite'
    monkeypatch.setattr(startup_migrate, 'db', fake_db)

    assert startup_migrate.run_startup_migrations(app) is False
    fake_db.engine.connect.assert_not_called()


def test_acquires_and_releases_advisory_lock_on_postgres(monkeypatch: pytest.MonkeyPatch) -> None:
    _reset_state()
    app = Flask(__name__)
    conn = MagicMock()
    fake_db = MagicMock()
    fake_db.engine.dialect.name = 'postgresql'
    fake_db.engine.connect.return_value.__enter__.return_value = conn

    monkeypatch.setattr(startup_migrate, 'db', fake_db)
    upgrade_mock = MagicMock()
    monkeypatch.setattr(startup_migrate, 'upgrade', upgrade_mock)

    assert startup_migrate.run_startup_migrations(app) is True
    assert startup_migrate.is_migrations_applied() is True
    upgrade_mock.assert_called_once()
    assert conn.execute.call_count == 2
    assert 'pg_advisory_lock' in str(conn.execute.call_args_list[0].args[0])
    assert 'pg_advisory_unlock' in str(conn.execute.call_args_list[1].args[0])


def test_handles_sleeping_db_operational_error_gracefully(monkeypatch: pytest.MonkeyPatch) -> None:
    _reset_state()
    app = Flask(__name__)
    fake_db = MagicMock()
    fake_db.engine.dialect.name = 'postgresql'
    fake_db.engine.connect.side_effect = OperationalError('stmt', {}, Exception('connection refused'))
    monkeypatch.setattr(startup_migrate, 'db', fake_db)

    assert startup_migrate.run_startup_migrations(app) is False
    assert startup_migrate.is_migrations_applied() is False


def test_retries_after_initial_operational_error(monkeypatch: pytest.MonkeyPatch) -> None:
    _reset_state()
    app = Flask(__name__)
    conn = MagicMock()
    fake_db = MagicMock()
    fake_db.engine.dialect.name = 'postgresql'
    fake_db.engine.connect.side_effect = [
        OperationalError('stmt', {}, Exception('connection refused')),
        MagicMock(__enter__=MagicMock(return_value=conn), __exit__=MagicMock(return_value=False)),
    ]
    monkeypatch.setattr(startup_migrate, 'db', fake_db)
    upgrade_mock = MagicMock()
    monkeypatch.setattr(startup_migrate, 'upgrade', upgrade_mock)

    assert startup_migrate.run_startup_migrations(app) is False
    assert startup_migrate.is_migrations_applied() is False

    assert startup_migrate.run_startup_migrations(app) is True
    assert startup_migrate.is_migrations_applied() is True
    upgrade_mock.assert_called_once()
