"""Resolve the portal origin dynamically from the incoming request."""

from __future__ import annotations

from typing import cast

from flask import has_request_context, request

from src.api.config import Config
from src.log_events import LogEvent
from src.logger import logger


def get_request_origin():
    """Return the validated request origin (scheme://host), or the primary CORS origin fallback."""
    in_request = has_request_context()
    request_attr_key = f'__cached_request_origin__{get_request_origin.__qualname__}'

    if in_request:
        cached = getattr(request, request_attr_key, None)
        if cached is not None:
            return cast(str, cached)

    allowed_origins = [origin.rstrip('/') for origin in Config.CORS_ORIGINS if origin]

    final_request_origin = ''
    parsed_origin: str | None = None
    real_ip: str | None = None
    if in_request:
        forwarded_host = (request.headers.get('X-Forwarded-Host') or '').split(',')[0].strip()
        host = forwarded_host or (request.host or '').strip()
        if host:
            forwarded_proto = (request.headers.get('X-Forwarded-Proto') or '').split(',')[0].strip().lower()
            scheme = forwarded_proto if forwarded_proto in {'http', 'https'} else (request.scheme or 'http').lower()
            parsed_origin = f'{scheme}://{host}'.rstrip('/')
            if parsed_origin in allowed_origins:
                final_request_origin = parsed_origin

        real_ip = request.headers.get('Fastly-Client-IP')
        if not real_ip:
            x_forwarded_for = request.headers.get('X-Forwarded-For') or ''
            real_ip = x_forwarded_for.split(',')[0].strip() if x_forwarded_for else request.remote_addr

    if not final_request_origin:
        fallback = allowed_origins[0] if allowed_origins else 'http://localhost:5175'
        final_request_origin = fallback

    logger.info(
        f'[{LogEvent.GET_REQUEST_ORIGIN}] {final_request_origin} from {real_ip}',
        allowed_origins=allowed_origins,
        parsed_origin=parsed_origin,
        **{k: request.headers.get(k) for k in ['X-Forwarded-Host', 'Fastly-Client-IP', 'X-Forwarded-For']},
    )
    if in_request:
        setattr(request, request_attr_key, final_request_origin)
    return final_request_origin
