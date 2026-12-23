"""Auto-wake a stopped Cloud SQL instance when ENABLE_SQL_AUTO_WAKE=true."""

import logging
import os
import threading
import time

import google.auth
import requests
from google.auth.transport.requests import Request as GoogleAuthRequest

from src.env import env_config

logger = logging.getLogger(__name__)

_WAKE_COOLDOWN_SECONDS = 60.0
_SQL_ADMIN_SCOPE = 'https://www.googleapis.com/auth/sqlservice.admin'
_wake_lock = threading.Lock()
_last_wake_attempt_at = 0.0


def _parse_cloud_sql_instance(value: str):
    parts = [p.strip() for p in value.split(':')]
    if len(parts) != 3 or not all(parts):
        return None
    return parts[0], parts[2]


def _wake_cloud_sql_instance(project_id: str, instance_name: str):
    url = f'https://sqladmin.googleapis.com/v1/projects/{project_id}/instances/{instance_name}'
    try:
        credentials, _ = google.auth.default(scopes=[_SQL_ADMIN_SCOPE])
        credentials.refresh(GoogleAuthRequest())
        headers = {'Authorization': f'Bearer {credentials.token}'}

        resp = requests.get(url, headers=headers, timeout=10)
        resp.raise_for_status()
        policy = resp.json().get('settings', {}).get('activationPolicy')
        if policy == 'ALWAYS':
            logger.info('Cloud SQL instance %s is already set to ALWAYS', instance_name)
            return

        patch_resp = requests.patch(url, headers=headers, json={'settings': {'activationPolicy': 'ALWAYS'}}, timeout=15)
        patch_resp.raise_for_status()
        logger.info('Triggered Cloud SQL auto-wake for %s (previous policy=%s)', instance_name, policy)
    except Exception:
        logger.exception('Failed to auto-wake Cloud SQL instance %s', instance_name)


def trigger_sql_auto_wake():
    """Trigger a debounced background Cloud SQL wake if ENABLE_SQL_AUTO_WAKE is enabled.

    Returns True when auto-wake is enabled and handled (including during cooldown).
    """
    if not env_config['ENABLE_SQL_AUTO_WAKE']:
        return False

    raw_instance = os.getenv('CLOUD_SQL_INSTANCE', '')
    parsed = _parse_cloud_sql_instance(raw_instance)
    if parsed is None:
        logger.warning('ENABLE_SQL_AUTO_WAKE=true but CLOUD_SQL_INSTANCE is invalid: %r', raw_instance)
        return False

    project_id, instance_name = parsed
    now = time.monotonic()
    with _wake_lock:
        global _last_wake_attempt_at
        if now - _last_wake_attempt_at < _WAKE_COOLDOWN_SECONDS:
            return True
        _last_wake_attempt_at = now

    threading.Thread(target=_wake_cloud_sql_instance, args=(project_id, instance_name), daemon=True).start()
    return True
