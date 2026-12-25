"""Create unification and auditing schemas and the 23 live Databricks tables.

Revision ID: 006_unif_audit_tables
Revises: 005_core_extraction
Create Date: 2026-12-20
"""

from alembic import op

from migrations.ergonosis_guard import require_ergonosis_database

revision = '006_unif_audit_tables'
down_revision = '005_core_extraction'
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


def upgrade():
    require_ergonosis_database()
    op.execute('CREATE SCHEMA IF NOT EXISTS unification')
    op.execute('CREATE SCHEMA IF NOT EXISTS auditing')

    op.execute(
        """
        CREATE TABLE unification.entity_links (
            organization_id INTEGER NOT NULL REFERENCES core.organizations(id),
            link_id TEXT NOT NULL,
            source_id TEXT NOT NULL,
            target_id TEXT NOT NULL,
            source_type TEXT NOT NULL,
            target_type TEXT NOT NULL,
            match_type TEXT NOT NULL,
            match_tier TEXT NOT NULL,
            confidence DOUBLE PRECISION NOT NULL,
            linkage_key TEXT NOT NULL,
            rationale TEXT,
            rule_version TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL,
            effective_from TIMESTAMPTZ NOT NULL,
            effective_to TIMESTAMPTZ,
            is_current INTEGER NOT NULL,
            superseded_by_link_id TEXT,
            superseded_in_run_id TEXT,
            user_id TEXT,
            PRIMARY KEY (organization_id, link_id)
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
        CREATE TABLE unification.link_feedback (
            organization_id INTEGER NOT NULL REFERENCES core.organizations(id),
            feedback_id TEXT NOT NULL,
            link_id TEXT NOT NULL,
            signal TEXT NOT NULL,
            source TEXT NOT NULL,
            reason TEXT,
            created_at TIMESTAMPTZ NOT NULL,
            processed INTEGER NOT NULL,
            PRIMARY KEY (organization_id, feedback_id)
        )
        """
    )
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
        CREATE TABLE unification.watermarks (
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
        CREATE TABLE unification.intent_log (
            organization_id INTEGER NOT NULL REFERENCES core.organizations(id),
            id BIGINT GENERATED ALWAYS AS IDENTITY,
            run_id TEXT NOT NULL,
            operation_type TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            planned_at TIMESTAMPTZ NOT NULL,
            committed INTEGER NOT NULL,
            PRIMARY KEY (organization_id, id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE unification.transactions (
            organization_id INTEGER NOT NULL REFERENCES core.organizations(id),
            transaction_id TEXT NOT NULL,
            account_id TEXT NOT NULL,
            amount DOUBLE PRECISION NOT NULL,
            date DATE NOT NULL,
            merchant_name TEXT,
            name TEXT,
            payment_channel TEXT,
            category TEXT,
            source TEXT NOT NULL,
            ingested_at TIMESTAMPTZ NOT NULL,
            raw_file_ref TEXT,
            PRIMARY KEY (organization_id, transaction_id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE unification.emails (
            organization_id INTEGER NOT NULL REFERENCES core.organizations(id),
            message_id TEXT NOT NULL,
            received_at TIMESTAMPTZ NOT NULL,
            sender TEXT,
            recipients TEXT NOT NULL,
            subject TEXT,
            body_preview TEXT,
            thread_id TEXT,
            source TEXT NOT NULL,
            ingested_at TIMESTAMPTZ NOT NULL,
            raw_file_ref TEXT,
            user_id TEXT NOT NULL,
            PRIMARY KEY (organization_id, message_id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE unification.calendar_events (
            organization_id INTEGER NOT NULL REFERENCES core.organizations(id),
            event_id TEXT NOT NULL,
            start_time TIMESTAMPTZ NOT NULL,
            end_time TIMESTAMPTZ NOT NULL,
            organizer TEXT NOT NULL,
            subject TEXT,
            attendees TEXT,
            location TEXT,
            source TEXT NOT NULL,
            ingested_at TIMESTAMPTZ NOT NULL,
            raw_file_ref TEXT,
            user_id TEXT NOT NULL,
            PRIMARY KEY (organization_id, event_id)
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
        CREATE TABLE unification.pipeline_locks (
            organization_id INTEGER NOT NULL REFERENCES core.organizations(id),
            lock_name TEXT NOT NULL,
            run_id TEXT NOT NULL,
            acquired_at TIMESTAMPTZ NOT NULL,
            expires_at TIMESTAMPTZ NOT NULL,
            PRIMARY KEY (organization_id, lock_name)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE unification.bd_accounts (
            organization_id INTEGER NOT NULL REFERENCES core.organizations(id),
            account_id TEXT NOT NULL,
            account_name TEXT NOT NULL,
            account_type TEXT NOT NULL,
            relationship_id TEXT NOT NULL,
            custodian TEXT,
            status TEXT,
            inception_date TEXT,
            source TEXT NOT NULL,
            ingested_at TIMESTAMPTZ NOT NULL,
            raw_file_ref TEXT,
            PRIMARY KEY (organization_id, account_id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE unification.bd_holdings (
            organization_id INTEGER NOT NULL REFERENCES core.organizations(id),
            holding_id TEXT NOT NULL,
            account_id TEXT NOT NULL,
            security_name TEXT NOT NULL,
            ticker TEXT,
            quantity DOUBLE PRECISION NOT NULL,
            market_value DOUBLE PRECISION NOT NULL,
            as_of_date TEXT NOT NULL,
            cost_basis DOUBLE PRECISION,
            asset_class TEXT,
            sector TEXT,
            source TEXT NOT NULL,
            ingested_at TIMESTAMPTZ NOT NULL,
            raw_file_ref TEXT,
            PRIMARY KEY (organization_id, holding_id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE unification.crm_contacts (
            organization_id INTEGER NOT NULL REFERENCES core.organizations(id),
            contact_id TEXT NOT NULL,
            name TEXT NOT NULL,
            first_name TEXT,
            last_name TEXT,
            contact_type TEXT NOT NULL,
            tags TEXT NOT NULL,
            email_addresses TEXT NOT NULL,
            primary_phone TEXT,
            household_name TEXT,
            household_id TEXT,
            household_role TEXT,
            assigned_to TEXT,
            client_since TEXT,
            spending DOUBLE PRECISION,
            source TEXT NOT NULL,
            ingested_at TIMESTAMPTZ NOT NULL,
            raw_file_ref TEXT,
            PRIMARY KEY (organization_id, contact_id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE unification.access_audit_log (
            organization_id INTEGER NOT NULL REFERENCES core.organizations(id),
            audit_id TEXT NOT NULL,
            event_time TIMESTAMPTZ NOT NULL,
            operation TEXT NOT NULL,
            caller TEXT NOT NULL,
            entity_id_hash TEXT,
            entity_type TEXT,
            run_id TEXT,
            result_count INTEGER,
            success INTEGER NOT NULL,
            PRIMARY KEY (organization_id, audit_id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE unification.deletion_audit (
            organization_id INTEGER NOT NULL REFERENCES core.organizations(id),
            deletion_id TEXT NOT NULL,
            entity_id TEXT NOT NULL,
            entity_type TEXT NOT NULL,
            requested_at TIMESTAMPTZ NOT NULL,
            completed_at TIMESTAMPTZ NOT NULL,
            rows_deleted INTEGER NOT NULL,
            performed_by TEXT NOT NULL,
            status TEXT NOT NULL,
            PRIMARY KEY (organization_id, deletion_id)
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
        CREATE TABLE auditing.flags (
            organization_id INTEGER NOT NULL REFERENCES core.organizations(id),
            flag_id TEXT NOT NULL,
            transaction_id TEXT NOT NULL,
            audit_run_id TEXT NOT NULL,
            severity_level TEXT,
            confidence_score DOUBLE PRECISION,
            explanation TEXT NOT NULL,
            supporting_evidence_links TEXT,
            reviewed BOOLEAN,
            human_decision TEXT,
            reviewer_id TEXT,
            review_timestamp TIMESTAMPTZ,
            reviewer_notes TEXT,
            created_at TIMESTAMPTZ,
            updated_at TIMESTAMPTZ,
            PRIMARY KEY (organization_id, flag_id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE auditing.audit_trail (
            organization_id INTEGER NOT NULL REFERENCES core.organizations(id),
            audit_run_id TEXT NOT NULL,
            log_sequence_number BIGINT NOT NULL,
            agent_name TEXT NOT NULL,
            tool_called TEXT NOT NULL,
            timestamp TIMESTAMPTZ,
            execution_time_ms BIGINT,
            input_data TEXT,
            output_summary TEXT,
            llm_model TEXT,
            llm_tokens_used BIGINT,
            llm_cost_dollars NUMERIC(10, 4),
            error_message TEXT,
            error_stack_trace TEXT,
            decision_chain TEXT,
            PRIMARY KEY (organization_id, audit_run_id, log_sequence_number)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE auditing.workflow_state (
            organization_id INTEGER NOT NULL REFERENCES core.organizations(id),
            audit_run_id TEXT NOT NULL,
            workflow_status TEXT,
            current_agent TEXT,
            completed_agents TEXT,
            pending_agents TEXT,
            intermediate_results TEXT,
            created_at TIMESTAMPTZ,
            updated_at TIMESTAMPTZ,
            PRIMARY KEY (organization_id, audit_run_id)
        )
        """
    )

    for table in _UNIFICATION_TABLES:
        op.execute(f'CREATE INDEX ix_{table}_organization_id ON unification.{table} (organization_id)')
    for table in _AUDITING_TABLES:
        op.execute(f'CREATE INDEX ix_{table}_organization_id ON auditing.{table} (organization_id)')


def downgrade():
    require_ergonosis_database()
    for table in reversed(_AUDITING_TABLES):
        op.execute(f'DROP TABLE IF EXISTS auditing.{table}')
    for table in reversed(_UNIFICATION_TABLES):
        op.execute(f'DROP TABLE IF EXISTS unification.{table}')
    op.execute('DROP SCHEMA IF EXISTS auditing')
    op.execute('DROP SCHEMA IF EXISTS unification')
