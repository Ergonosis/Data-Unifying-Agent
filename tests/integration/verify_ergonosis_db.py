"""Verify local database ergonosis schema split without touching portal.

Usage (from repo root):
  uv run python -m tests.integration.verify_ergonosis_db
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
CONTAINER = 'extraction-portal-postgres'
PORTAL_URL = 'postgresql://portal:portal@localhost:5434/portal'


class CheckFailed(Exception):
    pass


def psql(database: str, sql: str, user: str = 'portal') -> str:
    result = subprocess.run(
        ['docker', 'exec', CONTAINER, 'psql', '-U', user, '-d', database, '-v', 'ON_ERROR_STOP=1', '-Atc', sql],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise CheckFailed(result.stderr.strip() or result.stdout.strip())
    return result.stdout.strip()


def psql_script(database: str, sql: str, user: str = 'portal') -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ['docker', 'exec', '-i', CONTAINER, 'psql', '-U', user, '-d', database, '-v', 'ON_ERROR_STOP=1', '-At'],
        input=sql,
        capture_output=True,
        text=True,
        check=False,
    )


def check_portal_intact() -> None:
    version = psql('portal', 'SELECT version_num FROM alembic_version')
    if version != '004_billing_schema':
        raise CheckFailed(f'portal alembic expected 004_billing_schema, got {version!r}')
    schema = psql('portal', "SELECT schemaname FROM pg_tables WHERE tablename = 'organizations'")
    if schema != 'public':
        raise CheckFailed(f'portal.organizations expected in public, got {schema!r}')
    print('PASS: portal remains at 004_billing_schema with organizations in public')


def check_portal_upgrade_refused() -> None:
    env = os.environ.copy()
    env['FLASK_ENV'] = 'development'
    env['PORTAL_DB_LAYOUT'] = 'portal'
    env['EXTRACTION_PORTAL_DATABASE_URL'] = PORTAL_URL
    result = subprocess.run(
        ['uv', 'run', 'flask', '--app', 'src.api.app:create_app', 'db', 'upgrade'],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    combined = f'{result.stdout}\n{result.stderr}'
    if result.returncode == 0:
        raise CheckFailed('flask db upgrade against portal succeeded; expected refusal of revision 005')
    if 'Refusing to apply ergonosis schema migration' not in combined:
        raise CheckFailed(f'portal upgrade failed without the ergonosis guard message: {combined[-800:]}')
    version = psql('portal', 'SELECT version_num FROM alembic_version')
    if version != '004_billing_schema':
        raise CheckFailed(f'portal alembic changed to {version!r} after refused upgrade')
    print('PASS: Alembic 005+ refused on database portal')


def check_ergonosis_schemas() -> None:
    version = psql('ergonosis', 'SELECT version_num FROM alembic_version')
    if version != '008_simplify_unif':
        raise CheckFailed(f'ergonosis alembic expected 008_simplify_unif, got {version!r}')
    org_schema = psql('ergonosis', "SELECT schemaname FROM pg_tables WHERE tablename = 'organizations'")
    if org_schema != 'core':
        raise CheckFailed(f'ergonosis.organizations expected in core, got {org_schema!r}')
    users_schema = psql('ergonosis', "SELECT schemaname FROM pg_tables WHERE tablename = 'users'")
    if users_schema != 'extraction':
        raise CheckFailed(f'ergonosis.users expected in extraction, got {users_schema!r}')
    unification = psql('ergonosis', "SELECT count(*) FROM pg_tables WHERE schemaname = 'unification'")
    auditing = psql('ergonosis', "SELECT count(*) FROM pg_tables WHERE schemaname = 'auditing'")
    public_tables = psql('ergonosis', "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY 1")
    if unification != '16':
        raise CheckFailed(f'expected 16 unification tables, got {unification}')
    if auditing != '3':
        raise CheckFailed(f'expected 3 auditing tables, got {auditing}')
    if public_tables != 'alembic_version':
        raise CheckFailed(f'ergonosis public schema should only keep alembic_version, got {public_tables!r}')
    expected_tables = (
        'access_audit_log,bd_accounts,bd_holdings,calendar_events,crm_contacts,deletion_audit,'
        'emails,entity_links,intent_log,link_feedback,match_exceptions,pipeline_locks,pipeline_runs,'
        'transactions,user_privacy_events,watermarks'
    )
    actual_tables = psql(
        'ergonosis',
        "SELECT string_agg(tablename, ',' ORDER BY tablename) FROM pg_tables WHERE schemaname = 'unification'",
    )
    if actual_tables != expected_tables:
        raise CheckFailed(f'unexpected unification tables: {actual_tables!r}')
    dropped = psql(
        'ergonosis',
        "SELECT count(*) FROM pg_tables WHERE schemaname = 'unification' AND tablename IN ("
        "'run_log','run_metrics','watermarks_v2','unmatched_entities','ambiguous_matches',"
        "'user_consents','user_preferences')",
    )
    if dropped != '0':
        raise CheckFailed(f'replaced unification tables still present: {dropped}')
    watermark_user = psql(
        'ergonosis',
        "SELECT data_type || ':' || is_nullable || ':' || COALESCE(column_default, '') "
        'FROM information_schema.columns '
        "WHERE table_schema = 'unification' AND table_name = 'watermarks' AND column_name = 'user_id'",
    )
    if not watermark_user.startswith('text:NO:'):
        raise CheckFailed(f'watermarks.user_id expected TEXT NOT NULL, got {watermark_user!r}')
    exception_kind = psql(
        'ergonosis',
        "SELECT data_type || ':' || is_nullable "
        'FROM information_schema.columns '
        "WHERE table_schema = 'unification' AND table_name = 'match_exceptions' AND column_name = 'exception_kind'",
    )
    if exception_kind != 'text:NO':
        raise CheckFailed(f'match_exceptions.exception_kind expected TEXT NOT NULL, got {exception_kind!r}')
    txn_date = psql(
        'ergonosis',
        'SELECT data_type FROM information_schema.columns '
        "WHERE table_schema = 'unification' AND table_name = 'transactions' AND column_name = 'date'",
    )
    if txn_date != 'date':
        raise CheckFailed(f'transactions.date expected DATE, got {txn_date!r}')
    print('PASS: ergonosis schemas core/extraction/unification/auditing at revision 008')


def check_rls() -> None:
    forced = psql(
        'ergonosis',
        'SELECT relforcerowsecurity FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace '
        "WHERE n.nspname = 'unification' AND c.relname = 'transactions'",
    )
    if forced != 't':
        raise CheckFailed('unification.transactions RLS is not forced')
    print('PASS: unification.transactions FORCE RLS')


def check_role_grants() -> None:
    org_count = psql('ergonosis', 'SELECT count(*) FROM core.organizations', user='unification_app')
    if int(org_count) < 1:
        raise CheckFailed('unification_app could not SELECT core.organizations')
    denied = psql_script('ergonosis', 'SELECT count(*) FROM extraction.plaid_credentials;', user='unification_app')
    if denied.returncode == 0:
        raise CheckFailed('unification_app was able to read extraction.plaid_credentials')
    denied_audit = psql_script('ergonosis', 'SELECT count(*) FROM extraction.users;', user='auditing_app')
    if denied_audit.returncode == 0:
        raise CheckFailed('auditing_app was able to read extraction.users')
    print('PASS: unification/auditing roles can read core.organizations and cannot read extraction tables')


def check_rls_isolation() -> None:
    setup = """
INSERT INTO core.organizations (name, ms_tenant_id, created_at)
VALUES ('RLS Isolation Org B', 'rls-isolation-org-b', NOW())
ON CONFLICT (ms_tenant_id) DO NOTHING;
DELETE FROM unification.transactions WHERE transaction_id IN ('rls-txn-a', 'rls-txn-b');
INSERT INTO unification.transactions (
    organization_id, transaction_id, account_id, amount, date, source, ingested_at
)
SELECT id, 'rls-txn-a', 'acct-a', 10.0, DATE '2026-01-01', 'rls-test', NOW()
FROM core.organizations WHERE ms_tenant_id = '00000000-0000-0000-0000-0000000000de';
INSERT INTO unification.transactions (
    organization_id, transaction_id, account_id, amount, date, source, ingested_at
)
SELECT id, 'rls-txn-b', 'acct-b', 20.0, DATE '2026-01-02', 'rls-test', NOW()
FROM core.organizations WHERE ms_tenant_id = 'rls-isolation-org-b';
"""
    prepared = psql_script('ergonosis', setup)
    if prepared.returncode != 0:
        raise CheckFailed(prepared.stderr.strip() or prepared.stdout.strip())

    org_a = psql(
        'ergonosis', "SELECT id FROM core.organizations WHERE ms_tenant_id = '00000000-0000-0000-0000-0000000000de'"
    )
    org_b = psql('ergonosis', "SELECT id FROM core.organizations WHERE ms_tenant_id = 'rls-isolation-org-b'")
    if not org_a or not org_b:
        raise CheckFailed(f'missing RLS test orgs a={org_a!r} b={org_b!r}')

    unset = psql_script(
        'ergonosis',
        "SET ROLE unification_app; SELECT count(*) FROM unification.transactions WHERE transaction_id LIKE 'rls-txn-%';",
    )
    if unset.returncode != 0:
        raise CheckFailed(unset.stderr.strip() or unset.stdout.strip())
    if unset.stdout.strip().splitlines()[-1] != '0':
        raise CheckFailed(f'RLS should fail closed when app.current_org_id is unset, got {unset.stdout!r}')

    visible_a = psql_script(
        'ergonosis',
        'SET ROLE unification_app; '
        f"SELECT set_config('app.current_org_id', '{org_a}', false); "
        "SELECT transaction_id FROM unification.transactions WHERE transaction_id LIKE 'rls-txn-%' ORDER BY 1;",
    )
    if visible_a.returncode != 0:
        raise CheckFailed(visible_a.stderr.strip() or visible_a.stdout.strip())
    rows_a = [line for line in visible_a.stdout.splitlines() if line.startswith('rls-txn-')]
    if rows_a != ['rls-txn-a']:
        raise CheckFailed(f'org {org_a} should see only rls-txn-a, got {rows_a}')

    visible_b = psql_script(
        'ergonosis',
        'SET ROLE unification_app; '
        f"SELECT set_config('app.current_org_id', '{org_b}', false); "
        "SELECT transaction_id FROM unification.transactions WHERE transaction_id LIKE 'rls-txn-%' ORDER BY 1;",
    )
    if visible_b.returncode != 0:
        raise CheckFailed(visible_b.stderr.strip() or visible_b.stdout.strip())
    rows_b = [line for line in visible_b.stdout.splitlines() if line.startswith('rls-txn-')]
    if rows_b != ['rls-txn-b']:
        raise CheckFailed(f'org {org_b} should see only rls-txn-b, got {rows_b}')

    cleanup = """
DELETE FROM unification.transactions WHERE transaction_id IN ('rls-txn-a', 'rls-txn-b');
DELETE FROM core.organizations WHERE ms_tenant_id = 'rls-isolation-org-b';
"""
    cleaned = psql_script('ergonosis', cleanup)
    if cleaned.returncode != 0:
        raise CheckFailed(cleaned.stderr.strip() or cleaned.stdout.strip())
    print('PASS: cross-tenant RLS isolation with two local orgs')


def main() -> int:
    failed = 0
    checks = (
        check_portal_intact,
        check_portal_upgrade_refused,
        check_ergonosis_schemas,
        check_rls,
        check_role_grants,
        check_rls_isolation,
    )
    for check in checks:
        try:
            check()
        except CheckFailed as exc:
            print(f'FAIL: {exc}')
            failed += 1
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
