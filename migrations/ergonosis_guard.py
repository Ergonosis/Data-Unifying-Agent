"""Refuse ergonosis schema revisions on the intact portal database."""

from __future__ import annotations

from alembic import op
from sqlalchemy import text

ERGONOSIS_DB = 'ergonosis'


def require_ergonosis_database() -> None:
    bind = op.get_bind()
    name = bind.execute(text('SELECT current_database()')).scalar()
    if name != ERGONOSIS_DB:
        raise RuntimeError(
            f'Refusing to apply ergonosis schema migration on database {name!r}. '
            f'Keep database "portal" unchanged; run this revision only against "{ERGONOSIS_DB}".'
        )
