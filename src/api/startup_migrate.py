"""Concurrency-safe startup Alembic migrations using PostgreSQL advisory locks."""

import logging
import threading

from flask import Flask
from flask_migrate import upgrade
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from src.api.extensions import db
from src.env import env_config

logger = logging.getLogger(__name__)

_migration_lock = threading.Lock()
_migrations_applied = False


def is_migrations_applied() -> bool:
    """Return True if startup migrations have already succeeded in this process."""
    return _migrations_applied


def run_startup_migrations(app: Flask) -> bool:
    """Apply Alembic migrations once per process under a PostgreSQL advisory lock.

    Returns True if migrations are applied, False if skipped or deferred (e.g. sleeping DB).
    """
    global _migrations_applied
    if _migrations_applied:
        return True
    if app.config.get('TESTING'):
        return False

    with _migration_lock:
        if _migrations_applied:
            return True

        lock_id = env_config['MIGRATION_ADVISORY_LOCK_ID']
        try:
            with app.app_context():
                if db.engine.dialect.name != 'postgresql':
                    return False

                with db.engine.connect() as conn:
                    conn.execute(text('SELECT pg_advisory_lock(:lock_id)'), {'lock_id': lock_id})
                    try:
                        upgrade()
                        _migrations_applied = True
                        logger.info('Startup database migrations applied successfully')
                        return True
                    finally:
                        conn.execute(text('SELECT pg_advisory_unlock(:lock_id)'), {'lock_id': lock_id})
        except OperationalError:
            logger.warning('Database unavailable during startup migration; will retry on first request')
            return False
