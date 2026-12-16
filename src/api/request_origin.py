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

    OriginHeaders = TypedDict(
        'OriginHeaders',
        {'X-Forwarded-Host': NotRequired[str], 'X-Forwarded-Proto': NotRequired[str], 'request.host': NotRequired[str]},
    )
    headers = cast(
        OriginHeaders,
        (
            {k: request.headers.get(k) for k in ['X-Forwarded-Host', 'X-Forwarded-Proto']}
            | {'request.host': request.host}
        )
        if in_request
        else {},
    )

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

    # if not final_request_origin:
    #     fallback = allowed_origins[0] if allowed_origins else 'http://localhost:5175'
    #     final_request_origin = fallback

    # Do not log on GCP internal requests (e.g. liveness probe)
    if (headers.get('request.host') or '').split(':')[0] != '127.0.0.1':
        final_ip, final_ip_headers = _get_request_ip()
        logger.info(
            f'[{LogEvent.GET_REQUEST_ORIGIN.value}] {final_request_origin or "(untrusted host)"} from {final_ip}',
            allowed_origins=allowed_origins,
            parsed_origin=parsed_origin,
            **headers,
            **final_ip_headers,
        )
    if in_request:
        setattr(request, request_attr_key, final_request_origin)

    get_request_ip()  # print request ip
    return final_request_origin


def get_request_ip():
    final_ip, _ = _get_request_ip()
    return final_ip


def _get_request_ip():
    IpHeaders = TypedDict(
        'IpHeaders',
        {
            'Fastly-Client-IP': NotRequired[str],
            'X-Forwarded-For': NotRequired[str],
            'request.remote_addr': NotRequired[str],
        },
    )

    in_request = has_request_context()
    request_attr_key = f'__cached_request_ip__{get_request_ip.__qualname__}'
    if in_request:
        rv = getattr(request, request_attr_key, (None, None))
        cached_final_ip = cast(str | None, rv[0])
        cached_headers = cast(IpHeaders, rv[1])
        if cached_final_ip is not None:
            return cached_final_ip, cached_headers

    headers = cast(
        IpHeaders,
        (
            {k: request.headers.get(k) for k in ['Fastly-Client-IP', 'X-Forwarded-For']}
            | {'request.remote_addr': request.remote_addr if in_request else None}
        )
        if in_request
        else {},
    )

    final_ip: str | None = None
    if in_request:
        final_ip = headers.get('Fastly-Client-IP')
        if not final_ip:
            x_forwarded_for = headers.get('X-Forwarded-For') or ''
            final_ip = x_forwarded_for.split(',')[0].strip() if x_forwarded_for else request.remote_addr

    if in_request:
        setattr(request, request_attr_key, (final_ip, headers))
    return final_ip, headers
