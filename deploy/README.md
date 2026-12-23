# Deploy tooling

Database schema migrations run automatically at API startup under PostgreSQL `pg_advisory_lock` (`src/api/startup_migrate.py`), so no separate Cloud Run migration Job is required.
