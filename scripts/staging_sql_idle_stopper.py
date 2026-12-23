"""Stop the staging Cloud SQL instance after 1 hour of zero Cloud Run traffic."""

import datetime as dt
import logging
import os
import sys

import google.auth
import requests
from google.auth.transport.requests import Request as GoogleAuthRequest

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
logger = logging.getLogger(__name__)

_SCOPES = ('https://www.googleapis.com/auth/sqlservice.admin', 'https://www.googleapis.com/auth/monitoring.read')


def _parse_instance(raw: str) -> tuple[str, str]:
    parts = [p.strip() for p in raw.split(':')]
    if len(parts) != 3 or not all(parts):
        raise ValueError(f'Invalid CLOUD_SQL_INSTANCE: {raw!r}')
    return parts[0], parts[2]


def _get_sql_instance(project: str, instance: str, headers: dict[str, str]) -> dict:
    url = f'https://sqladmin.googleapis.com/v1/projects/{project}/instances/{instance}'
    resp = requests.get(url, headers=headers, timeout=15)
    resp.raise_for_status()
    return resp.json()


def _query_monitoring_series(project: str, filter_str: str, minutes: int, headers: dict[str, str]) -> list[dict]:
    now = dt.datetime.now(dt.UTC)
    start = now - dt.timedelta(minutes=minutes)
    url = f'https://monitoring.googleapis.com/v3/projects/{project}/timeSeries'
    params = {
        'filter': filter_str,
        'interval.startTime': start.isoformat().replace('+00:00', 'Z'),
        'interval.endTime': now.isoformat().replace('+00:00', 'Z'),
        'view': 'FULL',
    }
    resp = requests.get(url, headers=headers, params=params, timeout=15)
    resp.raise_for_status()
    return resp.json().get('timeSeries', [])


def _sum_points(series_list: list[dict]) -> int:
    total = 0
    for series in series_list:
        for point in series.get('points', []):
            val = point.get('value', {})
            total += int(val.get('int64Value', 0) or 0)
    return total


def _has_continuous_uptime(series_list: list[dict], minutes: int) -> bool:
    if not series_list:
        return False
    # Cloud SQL database/up emits 1-minute points; require near-full window coverage.
    points = [p for s in series_list for p in s.get('points', [])]
    if len(points) < max(1, minutes - 5):
        return False
    return all(
        bool(p.get('value', {}).get('boolValue', False) or int(p.get('value', {}).get('int64Value', 0) or 0))
        for p in points
    )


def stop_if_idle(cloud_sql_instance: str, cloud_run_service: str, idle_minutes: int = 60) -> bool:
    """Stop the staging Cloud SQL instance if it has been up >= idle_minutes with 0 requests.

    Returns True if a stop PATCH was issued, False otherwise.
    """
    project, instance = _parse_instance(cloud_sql_instance)
    credentials, _ = google.auth.default(scopes=list(_SCOPES))
    credentials.refresh(GoogleAuthRequest())
    headers = {'Authorization': f'Bearer {credentials.token}'}

    info = _get_sql_instance(project, instance, headers)
    state = info.get('state')
    policy = info.get('settings', {}).get('activationPolicy')
    if state != 'RUNNABLE' or policy != 'ALWAYS':
        logger.info('Instance %s is not active (state=%s, policy=%s); skipping', instance, state, policy)
        return False

    up_series = _query_monitoring_series(
        project,
        f'metric.type="cloudsql.googleapis.com/database/up" AND resource.labels.database_id="{project}:{instance}"',
        idle_minutes,
        headers,
    )
    if not _has_continuous_uptime(up_series, idle_minutes):
        logger.info('Instance %s has not been up for a full %d minutes; skipping', instance, idle_minutes)
        return False

    req_series = _query_monitoring_series(
        project,
        f'metric.type="run.googleapis.com/request_count" AND resource.labels.service_name="{cloud_run_service}"',
        idle_minutes,
        headers,
    )
    req_count = _sum_points(req_series)
    if req_count > 0:
        logger.info(
            'Service %s had %d requests in the last %d minutes; keeping SQL awake',
            cloud_run_service,
            req_count,
            idle_minutes,
        )
        return False

    url = f'https://sqladmin.googleapis.com/v1/projects/{project}/instances/{instance}'
    patch_resp = requests.patch(url, headers=headers, json={'settings': {'activationPolicy': 'NEVER'}}, timeout=15)
    patch_resp.raise_for_status()
    logger.info('Stopped idle staging Cloud SQL instance %s', instance)
    return True


def main() -> int:
    cloud_sql_instance = os.environ['CLOUD_SQL_INSTANCE']
    cloud_run_service = os.environ['PORTAL_GCP_CLOUD_RUN_SERVICE']
    idle_minutes = int(os.getenv('IDLE_MINUTES', '60'))
    stop_if_idle(cloud_sql_instance, cloud_run_service, idle_minutes=idle_minutes)
    return 0


if __name__ == '__main__':
    sys.exit(main())
