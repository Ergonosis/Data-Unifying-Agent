"""Create local database ergonosis beside portal and apply schema revisions 005-008.

Leaves database portal unchanged. Safe to re-run.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
CONTAINER = 'extraction-portal-postgres'
PORTAL_DB = 'portal'
ERGONOSIS_DB = 'ergonosis'
PORTAL_USER = 'portal'


def run(cmd: list[str], **kwargs) -> subprocess.CompletedProcess[str]:
    print('+', ' '.join(cmd))
    return subprocess.run(cmd, check=True, text=True, **kwargs)


def docker_psql(database: str, sql: str) -> str:
    result = run(
        ['docker', 'exec', CONTAINER, 'psql', '-U', PORTAL_USER, '-d', database, '-Atc', sql], capture_output=True
    )
    return result.stdout.strip()


def ensure_container() -> None:
    run(['docker', 'start', CONTAINER], capture_output=True)
    ready = subprocess.run(
        ['docker', 'exec', CONTAINER, 'pg_isready', '-U', PORTAL_USER, '-d', PORTAL_DB],
        capture_output=True,
        text=True,
        check=False,
    )
    if ready.returncode != 0:
        raise SystemExit(f'{CONTAINER} is not ready: {ready.stderr or ready.stdout}')


def ensure_database() -> None:
    exists = docker_psql('postgres', f"SELECT 1 FROM pg_database WHERE datname = '{ERGONOSIS_DB}'")
    if exists != '1':
        docker_psql('postgres', f'CREATE DATABASE {ERGONOSIS_DB}')


def copy_portal_if_empty() -> None:
    table_count = docker_psql(
        ERGONOSIS_DB, "SELECT count(*) FROM pg_tables WHERE schemaname IN ('public', 'core', 'extraction')"
    )
    if table_count != '0':
        print(f'{ERGONOSIS_DB} already has tables; skip copy')
        return
    dump = subprocess.run(
        ['docker', 'exec', CONTAINER, 'pg_dump', '-U', PORTAL_USER, '-d', PORTAL_DB, '--no-owner', '--no-acl'],
        check=True,
        capture_output=True,
    )
    restore = subprocess.run(
        ['docker', 'exec', '-i', CONTAINER, 'psql', '-U', PORTAL_USER, '-d', ERGONOSIS_DB],
        input=dump.stdout,
        check=True,
        capture_output=True,
    )
    if restore.returncode != 0:
        raise SystemExit(restore.stderr.decode() if isinstance(restore.stderr, bytes) else restore.stderr)


def upgrade_ergonosis() -> None:
    env = os.environ.copy()
    env['FLASK_ENV'] = 'development'
    env['PORTAL_DB_LAYOUT'] = 'ergonosis'
    env['EXTRACTION_PORTAL_DATABASE_URL'] = f'postgresql://{PORTAL_USER}:{PORTAL_USER}@localhost:5434/{ERGONOSIS_DB}'
    run(['uv', 'run', 'flask', '--app', 'src.api.app:create_app', 'db', 'upgrade'], cwd=REPO_ROOT, env=env)


def enable_local_role_logins() -> None:
    for role in ('portal_app', 'unification_app', 'auditing_app', 'migrator'):
        docker_psql(ERGONOSIS_DB, f"ALTER ROLE {role} LOGIN PASSWORD '{PORTAL_USER}'")
        docker_psql(ERGONOSIS_DB, f'GRANT {role} TO {PORTAL_USER}')


def assert_portal_untouched() -> None:
    version = docker_psql(PORTAL_DB, 'SELECT version_num FROM alembic_version')
    schema = docker_psql(PORTAL_DB, "SELECT schemaname FROM pg_tables WHERE tablename = 'organizations'")
    if schema != 'public':
        raise SystemExit(f'portal.organizations moved unexpectedly to schema {schema!r}')
    print(f'portal intact: alembic={version}, organizations schema={schema}')


def main() -> int:
    ensure_container()
    ensure_database()
    copy_portal_if_empty()
    upgrade_ergonosis()
    enable_local_role_logins()
    assert_portal_untouched()
    orgs = docker_psql(ERGONOSIS_DB, "SELECT schemaname FROM pg_tables WHERE tablename = 'organizations'")
    print(f'ergonosis organizations schema={orgs}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
