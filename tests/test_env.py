"""Tests for environment resolution and .env.{dev,staging,prod} loading."""

import os

import pytest

from src.env import _resolve_app_env, _resolve_flask_env, env_bool, load_env  # pyright: ignore[reportPrivateUsage]


def _clear_env_vars(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in (
        'APP_ENV',
        'FLASK_ENV',
        'ENABLE_DEV_LOGIN',
        'ENABLE_SQL_AUTO_WAKE',
        'CORS_ORIGINS',
        'PLAID_ENV',
        'STRIPE_ENV',
        'CLOUD_SQL_INSTANCE',
        'PORTAL_GCP_CLOUD_RUN_SERVICE',
        'GCP_SERVICE_SA_NAME',
    ):
        monkeypatch.delenv(key, raising=False)


def _clear_caches() -> None:
    _resolve_app_env.cache_clear()
    _resolve_flask_env.cache_clear()
    load_env.cache_clear()


def test_staging_under_flask_production(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_env_vars(monkeypatch)
    monkeypatch.setenv('FLASK_ENV', 'production')
    monkeypatch.setenv('APP_ENV', 'staging')
    _clear_caches()
    try:
        load_env()
        assert os.getenv('ENABLE_SQL_AUTO_WAKE') == 'true'
        assert env_bool('ENABLE_SQL_AUTO_WAKE', default=False) is True
        assert env_bool('ENABLE_DEV_LOGIN', default=False) is False
        assert os.getenv('PLAID_ENV') == 'sandbox'
        assert os.getenv('STRIPE_ENV') == 'sandbox'
        assert os.getenv('CORS_ORIGINS') == 'https://ergonosis-extraction-portal-staging.web.app'
        assert os.getenv('CLOUD_SQL_INSTANCE', '').endswith('extraction-portal-sql-staging')
        assert os.getenv('PORTAL_GCP_CLOUD_RUN_SERVICE') == 'extraction-portal-staging'
    finally:
        _clear_caches()


def test_prod_under_flask_production(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_env_vars(monkeypatch)
    monkeypatch.setenv('FLASK_ENV', 'production')
    monkeypatch.setenv('APP_ENV', 'prod')
    _clear_caches()
    try:
        load_env()
        assert env_bool('ENABLE_SQL_AUTO_WAKE', default=False) is False
        assert os.getenv('PLAID_ENV') == 'production'
        assert os.getenv('STRIPE_ENV') == 'production'
        assert os.getenv('CLOUD_SQL_INSTANCE', '').endswith('extraction-portal-sql')
    finally:
        _clear_caches()


def test_dev_under_flask_development(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_env_vars(monkeypatch)
    monkeypatch.setenv('FLASK_ENV', 'development')
    monkeypatch.setenv('APP_ENV', 'dev')
    _clear_caches()
    try:
        load_env()
        assert env_bool('ENABLE_SQL_AUTO_WAKE', default=False) is False
    finally:
        _clear_caches()


def test_resolve_app_env_guards(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_env_vars(monkeypatch)
    _clear_caches()
    try:
        with pytest.raises(ValueError, match='Expect env var APP_ENV'):
            _resolve_app_env()

        _resolve_app_env.cache_clear()
        monkeypatch.setenv('APP_ENV', 'qa')
        with pytest.raises(ValueError, match='Expect env var APP_ENV'):
            _resolve_app_env()

        _resolve_app_env.cache_clear()
        monkeypatch.setenv('APP_ENV', '  STAGING ')
        assert _resolve_app_env() == 'staging'
    finally:
        _clear_caches()


def test_resolve_flask_env_guards(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_env_vars(monkeypatch)
    _clear_caches()
    try:
        with pytest.raises(ValueError, match='Expect env var FLASK_ENV'):
            _resolve_flask_env()

        _resolve_flask_env.cache_clear()
        monkeypatch.setenv('FLASK_ENV', 'staging')
        with pytest.raises(ValueError, match='Expect env var FLASK_ENV'):
            _resolve_flask_env()

        _resolve_flask_env.cache_clear()
        monkeypatch.setenv('FLASK_ENV', '  PRODUCTION ')
        assert _resolve_flask_env() == 'production'
    finally:
        _clear_caches()


def test_enable_sql_auto_wake_defaults_false_when_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv('ENABLE_SQL_AUTO_WAKE', raising=False)
    assert env_bool('ENABLE_SQL_AUTO_WAKE', default=False) is False
