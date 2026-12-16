"""Resolve the portal origin dynamically from the incoming request."""

from __future__ import annotations

from typing import NotRequired, TypedDict, cast

from flask import has_request_context, request

from src.api.config import Config
from src.log_events import LogEvent
from src.logger import logger


def get_request_origin():
    in_request = has_request_context()
    request_attr_key = f'__cached_request_origin__{get_request_origin.__qualname__}'
    if in_request:
        cached = getattr(request, request_attr_key, None)
        if cached is not None:
            return cast(str, cached)

    allowed_origins = [origin.rstrip('/') for origin in Config.CORS_ORIGINS if origin]

    Headers = TypedDict('Headers', {'X-Forwarded-Host': NotRequired[str], 'X-Forwarded-Proto': NotRequired[str]})
    headers = cast(Headers, {k: request.headers.get(k) for k in ['X-Forwarded-Host', 'X-Forwarded-Proto']})

    final_request_origin = ''
    parsed_origin: str | None = None
    if in_request:
        forwarded_host = (headers.get('X-Forwarded-Host') or '').split(',')[0].strip()
        host = forwarded_host or (request.host or '').strip()
        if host:
            forwarded_proto = (headers.get('X-Forwarded-Proto') or '').split(',')[0].strip().lower()
            scheme = forwarded_proto if forwarded_proto in {'http', 'https'} else (request.scheme or 'http').lower()
            parsed_origin = f'{scheme}://{host}'.rstrip('/')
            if parsed_origin in allowed_origins:
                final_request_origin = parsed_origin

    if not final_request_origin:
        fallback = allowed_origins[0] if allowed_origins else 'http://localhost:5175'
        final_request_origin = fallback

    logger.info(
        f'[{LogEvent.GET_REQUEST_ORIGIN}] {final_request_origin}',
        allowed_origins=allowed_origins,
        parsed_origin=parsed_origin,
        **headers,
    )
    if in_request:
        setattr(request, request_attr_key, final_request_origin)

    get_request_ip()  # print request ip
    return final_request_origin


def get_request_ip():
    in_request = has_request_context()
    request_attr_key = f'__cached_request_ip__{get_request_ip.__qualname__}'
    if in_request:
        cached = getattr(request, request_attr_key, None)
        if cached is not None:
            return cast(str, cached)

    Headers = TypedDict('Headers', {'Fastly-Client-IP': NotRequired[str], 'X-Forwarded-For': NotRequired[str]})
    headers = cast(Headers, {k: request.headers.get(k) for k in ['Fastly-Client-IP', 'X-Forwarded-For']})

    final_ip: str | None = None
    if in_request:
        final_ip = headers.get('Fastly-Client-IP')
        if not final_ip:
            x_forwarded_for = headers.get('X-Forwarded-For') or ''
            final_ip = x_forwarded_for.split(',')[0].strip() if x_forwarded_for else request.remote_addr

    logger.info(f'[{LogEvent.GET_REQUEST_IP}] {final_ip}', **headers)
    if in_request:
        setattr(request, request_attr_key, final_ip)
    return final_ip
