"""Resolve the portal origin dynamically from the incoming request."""

from __future__ import annotations

from flask import has_request_context, request

from src.api.config import Config
from src.logger import logger


def get_request_origin():
    """Return the validated request origin (scheme://host), or the primary CORS origin fallback."""
    in_request = has_request_context()
    request_attr_key = f'__cached_request_origin_{get_request_origin.__name__}'
    if in_request:
        cached = getattr(request, request_attr_key, None)
        if cached is not None:
            return cached

    raw_origins = Config.CORS_ORIGINS
    allowed_origins = [origin.rstrip('/') for origin in raw_origins if origin]
    fallback = allowed_origins[0] if allowed_origins else 'http://localhost:5175'
    return_value = fallback

    candidate: str | None = None
    if in_request:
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
    )
    if in_request:
        setattr(request, request_attr_key, return_value)
    return return_value
