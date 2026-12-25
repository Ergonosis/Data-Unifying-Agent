"""Choose public portal tables vs schema-split ergonosis layout.

The live local/production portal keeps database ``portal`` and unqualified
``public`` tables. New-stack work uses database ``ergonosis`` with schemas
``core`` and ``extraction``. Layout is selected from ``PORTAL_DB_LAYOUT`` or
from the database name in ``EXTRACTION_PORTAL_DATABASE_URL``.
"""

from __future__ import annotations

import os
from urllib.parse import urlparse


def _normalize_url(url: str) -> str:
    return (
        url.replace('postgresql+psycopg://', 'postgresql://')
        .replace('postgresql+psycopg2://', 'postgresql://')
        .replace('postgres+psycopg://', 'postgresql://')
    )


def database_name(url: str | None = None) -> str:
    raw = url if url is not None else (os.getenv('EXTRACTION_PORTAL_DATABASE_URL') or '')
    if not raw:
        return ''
    path = urlparse(_normalize_url(raw)).path.lstrip('/')
    return path.split('?')[0]


def uses_ergonosis_layout(url: str | None = None) -> bool:
    override = (os.getenv('PORTAL_DB_LAYOUT') or '').strip().lower()
    if override in {'ergonosis', 'schemas'}:
        return True
    if override in {'portal', 'public'}:
        return False
    return database_name(url) == 'ergonosis'


def core_schema() -> str | None:
    return 'core' if uses_ergonosis_layout() else None


def extraction_schema() -> str | None:
    return 'extraction' if uses_ergonosis_layout() else None


def org_fk() -> str:
    return 'core.organizations.id' if uses_ergonosis_layout() else 'organizations.id'


def users_fk() -> str:
    return 'extraction.users.id' if uses_ergonosis_layout() else 'users.id'


def integrations_fk() -> str:
    return 'extraction.integrations.id' if uses_ergonosis_layout() else 'integrations.id'


def rate_limit_table() -> str:
    return 'extraction.rate_limit_buckets' if uses_ergonosis_layout() else 'rate_limit_buckets'


def sessions_table() -> str:
    return 'extraction.sessions' if uses_ergonosis_layout() else 'sessions'


def _table_args(schema: str | None, *constraints):
    if schema:
        return (*constraints, {'schema': schema})
    return constraints


def core_table_args(*constraints):
    return _table_args(core_schema(), *constraints)


def extraction_table_args(*constraints):
    return _table_args(extraction_schema(), *constraints)
