"""Portal vs ergonosis schema layout selection."""

from src.api.db_layout import database_name, extraction_schema, org_fk, rate_limit_table, uses_ergonosis_layout


def test_database_name_from_local_urls():
    assert database_name('postgresql://portal:portal@localhost:5434/portal') == 'portal'
    assert database_name('postgresql://portal:portal@localhost:5434/ergonosis') == 'ergonosis'


def test_portal_url_keeps_public_layout(monkeypatch):
    monkeypatch.delenv('PORTAL_DB_LAYOUT', raising=False)
    monkeypatch.setenv('EXTRACTION_PORTAL_DATABASE_URL', 'postgresql://portal:portal@localhost:5434/portal')
    assert uses_ergonosis_layout() is False
    assert extraction_schema() is None
    assert org_fk() == 'organizations.id'
    assert rate_limit_table() == 'rate_limit_buckets'


def test_ergonosis_url_uses_split_schemas(monkeypatch):
    monkeypatch.delenv('PORTAL_DB_LAYOUT', raising=False)
    monkeypatch.setenv('EXTRACTION_PORTAL_DATABASE_URL', 'postgresql://portal:portal@localhost:5434/ergonosis')
    assert uses_ergonosis_layout() is True
    assert extraction_schema() == 'extraction'
    assert org_fk() == 'core.organizations.id'
    assert rate_limit_table() == 'extraction.rate_limit_buckets'


def test_layout_override(monkeypatch):
    monkeypatch.setenv('EXTRACTION_PORTAL_DATABASE_URL', 'postgresql://portal:portal@localhost:5434/portal')
    monkeypatch.setenv('PORTAL_DB_LAYOUT', 'ergonosis')
    assert uses_ergonosis_layout() is True
    monkeypatch.setenv('PORTAL_DB_LAYOUT', 'portal')
    monkeypatch.setenv('EXTRACTION_PORTAL_DATABASE_URL', 'postgresql://portal:portal@localhost:5434/ergonosis')
    assert uses_ergonosis_layout() is False
