"""Least-privilege roles and fail-closed RLS for unification and auditing.

Revision ID: 007_rls_and_grants
Revises: 006_unif_audit_tables
Create Date: 2026-12-20
"""

from alembic import op

from migrations.ergonosis_guard import require_ergonosis_database

revision = '007_rls_and_grants'
down_revision = '006_unif_audit_tables'
branch_labels = None
depends_on = None

_UNIFICATION_TABLES = (
    'access_audit_log',
    'ambiguous_matches',
    'bd_accounts',
    'bd_holdings',
    'calendar_events',
    'crm_contacts',
    'deletion_audit',
    'emails',
    'entity_links',
    'intent_log',
    'link_feedback',
    'pipeline_locks',
    'run_log',
    'run_metrics',
    'transactions',
    'unmatched_entities',
    'user_consents',
    'user_preferences',
    'watermarks',
    'watermarks_v2',
)

_AUDITING_TABLES = ('flags', 'audit_trail', 'workflow_state')

_ROLES = ('migrator', 'portal_app', 'unification_app', 'auditing_app')


def _create_roles() -> None:
    for role in _ROLES:
        op.execute(
            f"""
            DO $$
            BEGIN
                IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{role}') THEN
                    CREATE ROLE {role} NOINHERIT;
                END IF;
            END
            $$;
            """
        )


def _enable_rls(schema: str, table: str) -> None:
    op.execute(f'ALTER TABLE {schema}.{table} ENABLE ROW LEVEL SECURITY')
    op.execute(f'ALTER TABLE {schema}.{table} FORCE ROW LEVEL SECURITY')
    op.execute(f'DROP POLICY IF EXISTS tenant_isolation ON {schema}.{table}')
    op.execute(
        f"""
        CREATE POLICY tenant_isolation ON {schema}.{table}
            USING (organization_id = NULLIF(current_setting('app.current_org_id', true), '')::integer)
            WITH CHECK (organization_id = NULLIF(current_setting('app.current_org_id', true), '')::integer)
        """
    )


def upgrade():
    require_ergonosis_database()
    _create_roles()
    op.execute('GRANT CONNECT ON DATABASE ergonosis TO portal_app, unification_app, auditing_app, migrator')
    op.execute('GRANT USAGE ON SCHEMA core, extraction TO portal_app')
    op.execute('GRANT USAGE ON SCHEMA core, unification TO unification_app')
    op.execute('GRANT USAGE ON SCHEMA core, unification, auditing TO auditing_app')
    op.execute('GRANT SELECT, INSERT, UPDATE, DELETE ON core.organizations TO portal_app')
    op.execute('GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA extraction TO portal_app')
    op.execute('GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA core TO portal_app')
    op.execute('GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA extraction TO portal_app')
    op.execute('GRANT SELECT ON core.organizations TO unification_app, auditing_app')
    op.execute('GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA unification TO unification_app')
    op.execute('GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA unification TO unification_app')
    op.execute('GRANT SELECT ON ALL TABLES IN SCHEMA unification TO auditing_app')
    op.execute('GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA auditing TO auditing_app')
    op.execute('GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA auditing TO auditing_app')

    for table in _UNIFICATION_TABLES:
        _enable_rls('unification', table)
    for table in _AUDITING_TABLES:
        _enable_rls('auditing', table)


def downgrade():
    require_ergonosis_database()
    for table in _UNIFICATION_TABLES:
        op.execute(f'DROP POLICY IF EXISTS tenant_isolation ON unification.{table}')
        op.execute(f'ALTER TABLE unification.{table} NO FORCE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE unification.{table} DISABLE ROW LEVEL SECURITY')
    for table in _AUDITING_TABLES:
        op.execute(f'DROP POLICY IF EXISTS tenant_isolation ON auditing.{table}')
        op.execute(f'ALTER TABLE auditing.{table} NO FORCE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE auditing.{table} DISABLE ROW LEVEL SECURITY')
