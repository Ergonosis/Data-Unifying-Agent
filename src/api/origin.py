"""Resolve the portal origin dynamically from the incoming request."""

from __future__ import annotations

from collections.abc import Sequence
from typing import cast

from flask import current_app, has_app_context, has_request_context, request

from src.api.config import Config


def get_request_origin() -> str:
    """Return the validated request origin (scheme://host), or the primary CORS origin fallback."""
    if has_app_context():
        raw_origins = (
            cast(
                Sequence[str],
                current_app.config.get('CORS_ORIGINS'),  # pyright: ignore[reportUnknownMemberType]
            )
            or []
        )
    else:
        raw_origins = Config.CORS_ORIGINS

    allowed_origins = [origin.rstrip('/') for origin in raw_origins if origin]
    fallback = allowed_origins[0] if allowed_origins else 'http://localhost:5175'

    if has_request_context():
        forwarded_host = (request.headers.get('X-Forwarded-Host') or '').split(',')[0].strip()
        forwarded_proto = (request.headers.get('X-Forwarded-Proto') or '').split(',')[0].strip().lower()
        host = forwarded_host or (request.host or '').strip()
        scheme = forwarded_proto if forwarded_proto in {'http', 'https'} else (request.scheme or 'http').lower()
        if host:
            candidate = f'{scheme}://{host}'.rstrip('/')
            if candidate in allowed_origins:
                return candidate

    return fallback
