"""Move portal tables into core and extraction schemas on database ergonosis.

Revision ID: 005_core_extraction
Revises: 004_billing_schema
Create Date: 2026-12-20
"""

from alembic import op

from migrations.ergonosis_guard import require_ergonosis_database

revision = '005_core_extraction'
down_revision = '004_billing_schema'
branch_labels = None
depends_on = None

_EXTRACTION_TABLES = (
    'users',
    'integrations',
    'plaid_credentials',
    'ms_graph_credentials',
    'ms_graph_permissions',
    'sessions',
    'session_revocations',
    'rate_limit_buckets',
    'platform_admins',
    'organization_billing',
    'billing_usage_ledger',
    'stripe_webhook_events',
    'billing_admin_events',
)


def upgrade():
    require_ergonosis_database()
    op.execute('CREATE SCHEMA IF NOT EXISTS core')
    op.execute('CREATE SCHEMA IF NOT EXISTS extraction')
    op.execute('ALTER TABLE IF EXISTS public.organizations SET SCHEMA core')
    for table in _EXTRACTION_TABLES:
        op.execute(f'ALTER TABLE IF EXISTS public.{table} SET SCHEMA extraction')


def downgrade():
    require_ergonosis_database()
    for table in reversed(_EXTRACTION_TABLES):
        op.execute(f'ALTER TABLE IF EXISTS extraction.{table} SET SCHEMA public')
    op.execute('ALTER TABLE IF EXISTS core.organizations SET SCHEMA public')
    op.execute('DROP SCHEMA IF EXISTS extraction')
    op.execute('DROP SCHEMA IF EXISTS core')
