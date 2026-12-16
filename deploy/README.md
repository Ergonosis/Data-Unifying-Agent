# Deploy tooling

- `migrate-portal-database.sh`: run `flask db upgrade` using the API image digest.

Automatic schema migration in the backend workflow is currently disabled; apply schema changes manually before deploying.
