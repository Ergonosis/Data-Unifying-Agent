"""Simplify unification operational tables after the lift-and-shift.

Revision ID: 008_simplify_unif
Revises: 007_rls_and_grants
Create Date: 2026-12-21
"""

from alembic import op
from sqlalchemy import text

from migrations.ergonosis_guard import require_ergonosis_database

revision = '008_simplify_unif'
down_revision = '007_rls_and_grants'
branch_labels = None
depends_on = None

_NEW_TABLES = ('pipeline_runs', 'match_exceptions', 'user_privacy_events')

_DROPPED_TABLES = (
    'run_log',
    'run_metrics',
    'watermarks_v2',
    'unmatched_entities',
    'ambiguous_matches',
    'user_consents',
    'user_preferences',
)


def _scalar(sql: str) -> int:
    return int(op.get_bind().execute(text(sql)).scalar() or 0)


def _assert_count(label: str, actual_sql: str, expected_sql: str) -> None:
    actual = _scalar(actual_sql)
    expected = _scalar(expected_sql)
    if actual != expected:
        raise RuntimeError(f'{label} count mismatch: copied {actual}, expected {expected}')


def _enable_rls(table: str) -> None:
    op.execute(f'ALTER TABLE unification.{table} ENABLE ROW LEVEL SECURITY')
    op.execute(f'ALTER TABLE unification.{table} FORCE ROW LEVEL SECURITY')
    op.execute(f'DROP POLICY IF EXISTS tenant_isolation ON unification.{table}')
    op.execute(
        f"""
        CREATE POLICY tenant_isolation ON unification.{table}
            USING (organization_id = NULLIF(current_setting('app.current_org_id', true), '')::integer)
            WITH CHECK (organization_id = NULLIF(current_setting('app.current_org_id', true), '')::integer)
        """
    )


def _grant_table(table: str) -> None:
    op.execute(f'GRANT SELECT, INSERT, UPDATE, DELETE ON unification.{table} TO unification_app')
    op.execute(f'GRANT SELECT ON unification.{table} TO auditing_app')


def _create_pipeline_runs() -> None:
    op.execute(
        """
        CREATE TABLE unification.pipeline_runs (
            organization_id INTEGER NOT NULL REFERENCES core.organizations(id),
            run_id TEXT NOT NULL,
            run_type TEXT NOT NULL,
            status TEXT,
            start_time TIMESTAMPTZ,
            end_time TIMESTAMPTZ,
            failure_reason TEXT,
            computed_at TIMESTAMPTZ,
            duration_seconds DOUBLE PRECISION,
            records_processed INTEGER NOT NULL,
            links_created INTEGER NOT NULL,
            unmatched_count INTEGER NOT NULL,
            ambiguous_count INTEGER NOT NULL,
            match_rate DOUBLE PRECISION,
            tier1_links INTEGER,
            tier2_links INTEGER,
            tier3_links INTEGER,
            tier1_avg_confidence DOUBLE PRECISION,
            tier2_avg_confidence DOUBLE PRECISION,
            tier3_avg_confidence DOUBLE PRECISION,
            tier3_min_confidence DOUBLE PRECISION,
            tier3_max_confidence DOUBLE PRECISION,
            conf_high_count INTEGER,
            conf_medium_count INTEGER,
            conf_low_count INTEGER,
            per_pair_json TEXT,
            unmatched_by_type_json TEXT,
            PRIMARY KEY (organization_id, run_id)
        )
        """
    )
    op.execute('CREATE INDEX ix_pipeline_runs_organization_id ON unification.pipeline_runs (organization_id)')


def _create_match_exceptions() -> None:
    op.execute(
        """
        CREATE TABLE unification.match_exceptions (
            organization_id INTEGER NOT NULL REFERENCES core.organizations(id),
            exception_id TEXT NOT NULL,
            exception_kind TEXT NOT NULL,
            entity_id TEXT,
            entity_type TEXT,
            target_type TEXT,
            reason_code TEXT,
            run_id TEXT,
            logged_at TIMESTAMPTZ NOT NULL,
            v2_processed INTEGER,
            user_id TEXT,
            ambiguity_id TEXT,
            source_entity_id TEXT,
            source_type TEXT,
            candidate_ids TEXT,
            candidate_scores TEXT,
            status TEXT,
            resolved_link_id TEXT,
            resolved_by TEXT,
            PRIMARY KEY (organization_id, exception_id),
            CONSTRAINT match_exceptions_kind_check CHECK (exception_kind IN ('unmatched', 'ambiguous'))
        )
        """
    )
    op.execute('CREATE INDEX ix_match_exceptions_organization_id ON unification.match_exceptions (organization_id)')


def _create_user_privacy_events() -> None:
    op.execute(
        """
        CREATE TABLE unification.user_privacy_events (
            organization_id INTEGER NOT NULL REFERENCES core.organizations(id),
            event_id TEXT NOT NULL,
            event_kind TEXT NOT NULL,
            source_id TEXT NOT NULL,
            user_id_hash TEXT NOT NULL,
            consent_type TEXT,
            granted INTEGER,
            granted_at TIMESTAMPTZ,
            expires_at TIMESTAMPTZ,
            opted_out INTEGER,
            updated_at TIMESTAMPTZ NOT NULL,
            source TEXT NOT NULL,
            run_id TEXT,
            PRIMARY KEY (organization_id, event_id),
            CONSTRAINT user_privacy_events_kind_check CHECK (event_kind IN ('consent', 'preference'))
        )
        """
    )
    op.execute(
        'CREATE INDEX ix_user_privacy_events_organization_id ON unification.user_privacy_events (organization_id)'
    )


def _copy_pipeline_runs() -> None:
    op.execute(
        """
        INSERT INTO unification.pipeline_runs (
            organization_id, run_id, run_type, status, start_time, end_time, failure_reason,
            computed_at, duration_seconds, records_processed, links_created, unmatched_count,
            ambiguous_count, match_rate, tier1_links, tier2_links, tier3_links,
            tier1_avg_confidence, tier2_avg_confidence, tier3_avg_confidence,
            tier3_min_confidence, tier3_max_confidence, conf_high_count, conf_medium_count,
            conf_low_count, per_pair_json, unmatched_by_type_json
        )
        SELECT
            COALESCE(m.organization_id, l.organization_id),
            COALESCE(m.run_id, l.run_id),
            COALESCE(m.run_type, l.run_type),
            l.status,
            l.start_time,
            l.end_time,
            l.failure_reason,
            m.computed_at,
            m.duration_seconds,
            COALESCE(m.records_processed, l.records_processed, 0),
            COALESCE(m.links_created, l.links_created, 0),
            COALESCE(m.unmatched_count, l.unmatched_count, 0),
            COALESCE(m.ambiguous_count, l.ambiguous_count, 0),
            m.match_rate,
            m.tier1_links,
            m.tier2_links,
            m.tier3_links,
            m.tier1_avg_confidence,
            m.tier2_avg_confidence,
            m.tier3_avg_confidence,
            m.tier3_min_confidence,
            m.tier3_max_confidence,
            m.conf_high_count,
            m.conf_medium_count,
            m.conf_low_count,
            m.per_pair_json,
            m.unmatched_by_type_json
        FROM unification.run_log l
        FULL OUTER JOIN unification.run_metrics m
            ON l.organization_id = m.organization_id AND l.run_id = m.run_id
        """
    )
    _assert_count(
        'pipeline_runs',
        'SELECT count(*) FROM unification.pipeline_runs',
        """
        SELECT count(*) FROM (
            SELECT organization_id, run_id FROM unification.run_log
            UNION
            SELECT organization_id, run_id FROM unification.run_metrics
        ) runs
        """,
    )


def _reshape_watermarks() -> None:
    op.execute(
        """
        CREATE TABLE unification.watermarks_next (
            organization_id INTEGER NOT NULL REFERENCES core.organizations(id),
            entity_type TEXT NOT NULL,
            user_id TEXT NOT NULL DEFAULT 'FIRM',
            last_processed_at TIMESTAMPTZ NOT NULL,
            run_id TEXT NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            PRIMARY KEY (organization_id, entity_type, user_id)
        )
        """
    )
    op.execute(
        """
        INSERT INTO unification.watermarks_next (
            organization_id, entity_type, user_id, last_processed_at, run_id, updated_at
        )
        SELECT organization_id, entity_type, 'FIRM', last_processed_at, run_id, updated_at
        FROM unification.watermarks
        """
    )
    op.execute(
        """
        INSERT INTO unification.watermarks_next (
            organization_id, entity_type, user_id, last_processed_at, run_id, updated_at
        )
        SELECT organization_id, entity_type, user_id, last_processed_at, run_id, updated_at
        FROM unification.watermarks_v2
        ON CONFLICT (organization_id, entity_type, user_id) DO UPDATE SET
            last_processed_at = EXCLUDED.last_processed_at,
            run_id = EXCLUDED.run_id,
            updated_at = EXCLUDED.updated_at
        """
    )
    _assert_count(
        'watermarks',
        'SELECT count(*) FROM unification.watermarks_next',
        """
        SELECT count(*) FROM (
            SELECT organization_id, entity_type, 'FIRM'::text AS user_id FROM unification.watermarks
            UNION
            SELECT organization_id, entity_type, user_id FROM unification.watermarks_v2
        ) cursors
        """,
    )
    op.execute('DROP TABLE unification.watermarks')
    op.execute('DROP TABLE unification.watermarks_v2')
    op.execute('ALTER TABLE unification.watermarks_next RENAME TO watermarks')
    op.execute('CREATE INDEX ix_watermarks_organization_id ON unification.watermarks (organization_id)')


def _copy_match_exceptions() -> None:
    op.execute(
        """
        INSERT INTO unification.match_exceptions (
            organization_id, exception_id, exception_kind, entity_id, entity_type, target_type,
            reason_code, run_id, logged_at, v2_processed, user_id
        )
        SELECT
            organization_id,
            'unmatched:' || entity_id || ':' || run_id || ':' || target_type,
            'unmatched',
            entity_id,
            entity_type,
            target_type,
            reason_code,
            run_id,
            logged_at,
            v2_processed,
            user_id
        FROM unification.unmatched_entities
        """
    )
    op.execute(
        """
        INSERT INTO unification.match_exceptions (
            organization_id, exception_id, exception_kind, logged_at, user_id, ambiguity_id,
            source_entity_id, source_type, target_type, candidate_ids, candidate_scores,
            status, resolved_link_id, resolved_by
        )
        SELECT
            organization_id,
            'ambiguous:' || ambiguity_id,
            'ambiguous',
            logged_at,
            user_id,
            ambiguity_id,
            source_entity_id,
            source_type,
            target_type,
            candidate_ids,
            candidate_scores,
            status,
            resolved_link_id,
            resolved_by
        FROM unification.ambiguous_matches
        """
    )
    _assert_count(
        'match_exceptions',
        'SELECT count(*) FROM unification.match_exceptions',
        """
        SELECT
            (SELECT count(*) FROM unification.unmatched_entities)
            + (SELECT count(*) FROM unification.ambiguous_matches)
        """,
    )


def _copy_user_privacy_events() -> None:
    op.execute(
        """
        INSERT INTO unification.user_privacy_events (
            organization_id, event_id, event_kind, source_id, user_id_hash, consent_type,
            granted, granted_at, expires_at, updated_at, source, run_id
        )
        SELECT
            organization_id,
            'consent:' || consent_id,
            'consent',
            consent_id,
            user_id_hash,
            consent_type,
            granted,
            granted_at,
            expires_at,
            granted_at,
            source,
            run_id
        FROM unification.user_consents
        """
    )
    op.execute(
        """
        INSERT INTO unification.user_privacy_events (
            organization_id, event_id, event_kind, source_id, user_id_hash, opted_out,
            updated_at, source
        )
        SELECT
            organization_id,
            'preference:' || pref_id,
            'preference',
            pref_id,
            user_id_hash,
            opted_out,
            updated_at,
            source
        FROM unification.user_preferences
        """
    )
    _assert_count(
        'user_privacy_events',
        'SELECT count(*) FROM unification.user_privacy_events',
        """
        SELECT
            (SELECT count(*) FROM unification.user_consents)
            + (SELECT count(*) FROM unification.user_preferences)
        """,
    )


def upgrade():
    require_ergonosis_database()
    _create_pipeline_runs()
    _create_match_exceptions()
    _create_user_privacy_events()
    _copy_pipeline_runs()
    _reshape_watermarks()
    _copy_match_exceptions()
    _copy_user_privacy_events()
    for table in _DROPPED_TABLES:
        if table == 'watermarks_v2':
            continue
        op.execute(f'DROP TABLE unification.{table}')
    for table in (*_NEW_TABLES, 'watermarks'):
        _enable_rls(table)
        _grant_table(table)


def _recreate_legacy_tables() -> None:
    op.execute(
        """
        CREATE TABLE unification.run_log (
            organization_id INTEGER NOT NULL REFERENCES core.organizations(id),
            run_id TEXT NOT NULL,
            run_type TEXT NOT NULL,
            status TEXT NOT NULL,
            start_time TIMESTAMPTZ NOT NULL,
            end_time TIMESTAMPTZ,
            records_processed INTEGER NOT NULL,
            links_created INTEGER NOT NULL,
            unmatched_count INTEGER NOT NULL,
            ambiguous_count INTEGER NOT NULL,
            failure_reason TEXT,
            PRIMARY KEY (organization_id, run_id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE unification.run_metrics (
            organization_id INTEGER NOT NULL REFERENCES core.organizations(id),
            run_id TEXT NOT NULL,
            run_type TEXT NOT NULL,
            computed_at TIMESTAMPTZ NOT NULL,
            duration_seconds DOUBLE PRECISION,
            records_processed INTEGER NOT NULL,
            links_created INTEGER NOT NULL,
            unmatched_count INTEGER NOT NULL,
            ambiguous_count INTEGER NOT NULL,
            match_rate DOUBLE PRECISION NOT NULL,
            tier1_links INTEGER NOT NULL,
            tier2_links INTEGER NOT NULL,
            tier3_links INTEGER NOT NULL,
            tier1_avg_confidence DOUBLE PRECISION,
            tier2_avg_confidence DOUBLE PRECISION,
            tier3_avg_confidence DOUBLE PRECISION,
            tier3_min_confidence DOUBLE PRECISION,
            tier3_max_confidence DOUBLE PRECISION,
            conf_high_count INTEGER NOT NULL,
            conf_medium_count INTEGER NOT NULL,
            conf_low_count INTEGER NOT NULL,
            per_pair_json TEXT NOT NULL,
            unmatched_by_type_json TEXT NOT NULL,
            PRIMARY KEY (organization_id, run_id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE unification.watermarks_legacy (
            organization_id INTEGER NOT NULL REFERENCES core.organizations(id),
            entity_type TEXT NOT NULL,
            last_processed_at TIMESTAMPTZ NOT NULL,
            run_id TEXT NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            PRIMARY KEY (organization_id, entity_type)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE unification.watermarks_v2 (
            organization_id INTEGER NOT NULL REFERENCES core.organizations(id),
            entity_type TEXT NOT NULL,
            user_id TEXT NOT NULL DEFAULT 'FIRM',
            last_processed_at TIMESTAMPTZ NOT NULL,
            run_id TEXT NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            PRIMARY KEY (organization_id, entity_type, user_id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE unification.unmatched_entities (
            organization_id INTEGER NOT NULL REFERENCES core.organizations(id),
            entity_id TEXT NOT NULL,
            entity_type TEXT NOT NULL,
            target_type TEXT NOT NULL DEFAULT '',
            reason_code TEXT NOT NULL,
            run_id TEXT NOT NULL,
            logged_at TIMESTAMPTZ NOT NULL,
            v2_processed INTEGER NOT NULL,
            user_id TEXT,
            PRIMARY KEY (organization_id, entity_id, run_id, target_type)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE unification.ambiguous_matches (
            organization_id INTEGER NOT NULL REFERENCES core.organizations(id),
            ambiguity_id TEXT NOT NULL,
            source_entity_id TEXT NOT NULL,
            source_type TEXT,
            target_type TEXT,
            candidate_ids TEXT NOT NULL,
            candidate_scores TEXT NOT NULL,
            status TEXT NOT NULL,
            resolved_link_id TEXT,
            resolved_by TEXT,
            logged_at TIMESTAMPTZ NOT NULL,
            user_id TEXT,
            PRIMARY KEY (organization_id, ambiguity_id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE unification.user_consents (
            organization_id INTEGER NOT NULL REFERENCES core.organizations(id),
            consent_id TEXT NOT NULL,
            user_id_hash TEXT NOT NULL,
            consent_type TEXT NOT NULL,
            granted INTEGER NOT NULL,
            granted_at TIMESTAMPTZ NOT NULL,
            expires_at TIMESTAMPTZ,
            source TEXT NOT NULL,
            run_id TEXT,
            PRIMARY KEY (organization_id, consent_id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE unification.user_preferences (
            organization_id INTEGER NOT NULL REFERENCES core.organizations(id),
            pref_id TEXT NOT NULL,
            user_id_hash TEXT NOT NULL,
            opted_out INTEGER NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            source TEXT NOT NULL,
            PRIMARY KEY (organization_id, pref_id)
        )
        """
    )


def downgrade():
    require_ergonosis_database()
    _recreate_legacy_tables()
    op.execute(
        """
        INSERT INTO unification.run_log (
            organization_id, run_id, run_type, status, start_time, records_processed,
            links_created, unmatched_count, ambiguous_count, end_time, failure_reason
        )
        SELECT
            organization_id, run_id, run_type, COALESCE(status, 'UNKNOWN'),
            COALESCE(start_time, computed_at, NOW()), records_processed, links_created,
            unmatched_count, ambiguous_count, end_time, failure_reason
        FROM unification.pipeline_runs
        WHERE status IS NOT NULL OR start_time IS NOT NULL
        """
    )
    op.execute(
        """
        INSERT INTO unification.run_metrics (
            organization_id, run_id, run_type, computed_at, duration_seconds, records_processed,
            links_created, unmatched_count, ambiguous_count, match_rate, tier1_links, tier2_links,
            tier3_links, tier1_avg_confidence, tier2_avg_confidence, tier3_avg_confidence,
            tier3_min_confidence, tier3_max_confidence, conf_high_count, conf_medium_count,
            conf_low_count, per_pair_json, unmatched_by_type_json
        )
        SELECT
            organization_id, run_id, run_type, COALESCE(computed_at, start_time, NOW()),
            duration_seconds, records_processed, links_created, unmatched_count, ambiguous_count,
            COALESCE(match_rate, 0), COALESCE(tier1_links, 0), COALESCE(tier2_links, 0),
            COALESCE(tier3_links, 0), tier1_avg_confidence, tier2_avg_confidence,
            tier3_avg_confidence, tier3_min_confidence, tier3_max_confidence,
            COALESCE(conf_high_count, 0), COALESCE(conf_medium_count, 0), COALESCE(conf_low_count, 0),
            COALESCE(per_pair_json, '{}'), COALESCE(unmatched_by_type_json, '{}')
        FROM unification.pipeline_runs
        WHERE computed_at IS NOT NULL OR match_rate IS NOT NULL
        """
    )
    op.execute(
        """
        INSERT INTO unification.watermarks_legacy (
            organization_id, entity_type, last_processed_at, run_id, updated_at
        )
        SELECT organization_id, entity_type, last_processed_at, run_id, updated_at
        FROM unification.watermarks
        WHERE user_id = 'FIRM'
        """
    )
    op.execute(
        """
        INSERT INTO unification.watermarks_v2 (
            organization_id, entity_type, user_id, last_processed_at, run_id, updated_at
        )
        SELECT organization_id, entity_type, user_id, last_processed_at, run_id, updated_at
        FROM unification.watermarks
        """
    )
    op.execute(
        """
        INSERT INTO unification.unmatched_entities (
            organization_id, entity_id, entity_type, target_type, reason_code, run_id,
            logged_at, v2_processed, user_id
        )
        SELECT
            organization_id, entity_id, entity_type, COALESCE(target_type, ''), reason_code,
            run_id, logged_at, COALESCE(v2_processed, 0), user_id
        FROM unification.match_exceptions
        WHERE exception_kind = 'unmatched'
        """
    )
    op.execute(
        """
        INSERT INTO unification.ambiguous_matches (
            organization_id, ambiguity_id, source_entity_id, source_type, target_type,
            candidate_ids, candidate_scores, status, resolved_link_id, resolved_by,
            logged_at, user_id
        )
        SELECT
            organization_id, ambiguity_id, source_entity_id, source_type, target_type,
            candidate_ids, candidate_scores, status, resolved_link_id, resolved_by,
            logged_at, user_id
        FROM unification.match_exceptions
        WHERE exception_kind = 'ambiguous'
        """
    )
    op.execute(
        """
        INSERT INTO unification.user_consents (
            organization_id, consent_id, user_id_hash, consent_type, granted, granted_at,
            expires_at, source, run_id
        )
        SELECT
            organization_id, source_id, user_id_hash, consent_type, granted, granted_at,
            expires_at, source, run_id
        FROM unification.user_privacy_events
        WHERE event_kind = 'consent'
        """
    )
    op.execute(
        """
        INSERT INTO unification.user_preferences (
            organization_id, pref_id, user_id_hash, opted_out, updated_at, source
        )
        SELECT organization_id, source_id, user_id_hash, opted_out, updated_at, source
        FROM unification.user_privacy_events
        WHERE event_kind = 'preference'
        """
    )
    op.execute('DROP TABLE unification.pipeline_runs')
    op.execute('DROP TABLE unification.match_exceptions')
    op.execute('DROP TABLE unification.user_privacy_events')
    op.execute('DROP TABLE unification.watermarks')
    op.execute('ALTER TABLE unification.watermarks_legacy RENAME TO watermarks')
    for table in (
        'run_log',
        'run_metrics',
        'watermarks',
        'watermarks_v2',
        'unmatched_entities',
        'ambiguous_matches',
        'user_consents',
        'user_preferences',
    ):
        op.execute(f'CREATE INDEX ix_{table}_organization_id ON unification.{table} (organization_id)')
        _enable_rls(table)
        _grant_table(table)
