"""Tests for Cloud SQL auto-wake helper."""

from unittest.mock import MagicMock

import pytest

from src.api import sql_auto_wake
from src.env import env_config


def _reset_cooldown() -> None:
    sql_auto_wake._last_wake_attempt_at = 0.0  # pyright: ignore[reportPrivateUsage]


def test_auto_wake_disabled_returns_false(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(env_config, 'ENABLE_SQL_AUTO_WAKE', False)
    _reset_cooldown()
    assert sql_auto_wake.trigger_sql_auto_wake() is False


def test_auto_wake_patches_when_stopped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(env_config, 'ENABLE_SQL_AUTO_WAKE', True)
    monkeypatch.setenv('CLOUD_SQL_INSTANCE', 'proj:us-central1:inst-staging')
    _reset_cooldown()

    creds = MagicMock(token='tok')
    monkeypatch.setattr(sql_auto_wake.google.auth, 'default', lambda scopes: (creds, 'proj'))

    get_resp = MagicMock()
    get_resp.json.return_value = {'settings': {'activationPolicy': 'NEVER'}}
    patch_resp = MagicMock()

    monkeypatch.setattr(sql_auto_wake.requests, 'get', MagicMock(return_value=get_resp))
    patch_mock = MagicMock(return_value=patch_resp)
    monkeypatch.setattr(sql_auto_wake.requests, 'patch', patch_mock)

    sql_auto_wake._wake_cloud_sql_instance('proj', 'inst-staging')  # pyright: ignore[reportPrivateUsage]
    patch_mock.assert_called_once()


def test_auto_wake_skips_patch_when_already_always(monkeypatch: pytest.MonkeyPatch) -> None:
    creds = MagicMock(token='tok')
    monkeypatch.setattr(sql_auto_wake.google.auth, 'default', lambda scopes: (creds, 'proj'))

    get_resp = MagicMock()
    get_resp.json.return_value = {'settings': {'activationPolicy': 'ALWAYS'}}
    monkeypatch.setattr(sql_auto_wake.requests, 'get', MagicMock(return_value=get_resp))
    patch_mock = MagicMock()
    monkeypatch.setattr(sql_auto_wake.requests, 'patch', patch_mock)

    sql_auto_wake._wake_cloud_sql_instance('proj', 'inst-staging')  # pyright: ignore[reportPrivateUsage]
    patch_mock.assert_not_called()


def test_auto_wake_cooldown_debounces_threads(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(env_config, 'ENABLE_SQL_AUTO_WAKE', True)
    monkeypatch.setenv('CLOUD_SQL_INSTANCE', 'proj:us-central1:inst-staging')
    _reset_cooldown()

    spawned: list[object] = []

    class FakeThread:
        def __init__(self, target, args, daemon):
            spawned.append((target, args, daemon))

        def start(self) -> None:
            pass

    monkeypatch.setattr(sql_auto_wake.threading, 'Thread', FakeThread)

    assert sql_auto_wake.trigger_sql_auto_wake() is True
    assert sql_auto_wake.trigger_sql_auto_wake() is True
    assert len(spawned) == 1
