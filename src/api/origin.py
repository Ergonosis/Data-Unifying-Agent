"""Resolve the portal origin dynamically from the incoming request."""

from __future__ import annotations

from flask import has_request_context, request
from structlog.contextvars import bound_contextvars

from src.api.config import Config
from src.logger import logger


def get_request_origin():
    """Return the validated request origin (scheme://host), or the primary CORS origin fallback."""
    with bound_contextvars(event='get_request_origin'):  # todo: debug
        raw_origins = Config.CORS_ORIGINS
        allowed_origins = [origin.rstrip('/') for origin in raw_origins if origin]
        fallback = allowed_origins[0] if allowed_origins else 'http://localhost:5175'
        return_value = fallback

        candidate = ''
        if has_request_context():
            forwarded_host = (request.headers.get('X-Forwarded-Host') or '').split(',')[0].strip()
            forwarded_proto = (request.headers.get('X-Forwarded-Proto') or '').split(',')[0].strip().lower()
            host = forwarded_host or (request.host or '').strip()
            scheme = forwarded_proto if forwarded_proto in {'http', 'https'} else (request.scheme or 'http').lower()
            if host:
                candidate = f'{scheme}://{host}'.rstrip('/')
                if candidate in allowed_origins:
                    return_value = candidate

        logger.info(
            f'get_request_origin {return_value}',
            allowed_origins=allowed_origins,
            candidate=candidate,
            candidate_in_allowed_origins=candidate in allowed_origins,
        )  # todo: debug

        return return_value
