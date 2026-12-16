"""Tests for dynamic request origin resolution and redirect URI construction."""

from __future__ import annotations

from flask import Flask

from src.api.auth.msal_client import sso_redirect_uri
from src.api.auth.session_utils import safe_post_login_url
from src.api.msgraph_bp.msal_graph import graph_redirect_uri
from src.api.msgraph_bp.service import portal_post_connect_url
from src.api.request_origin import get_request_origin
from src.billing.settings import portal_base_url


def _make_app() -> Flask:
    app = Flask(__name__)
    app.config['CORS_ORIGINS'] = [
        'https://portal.ergonosis.tech/',
        'https://ergonosis-extraction-portal.web.app',
        'http://localhost:5175',
    ]
    app.config['MS_REDIRECT_API_PATH'] = '/api/auth/callback'
    app.config['MS_GRAPH_REDIRECT_API_PATH'] = '/api/msgraph/callback'
    app.config['PORTAL_POST_LOGIN_PATH'] = '/connections'
    return app


def test_get_request_origin_direct_host():
    app = _make_app()
    with app.test_request_context('/api/auth/login', base_url='http://localhost:5175'):
        assert get_request_origin() == 'http://localhost:5175'


def test_get_request_origin_forwarded_headers_multiple_domains():
    app = _make_app()
    with app.test_request_context(
        '/api/auth/login',
        base_url='https://extraction-portal-xyz.a.run.app',
        headers={
            'X-Forwarded-Host': 'ergonosis-extraction-portal.web.app, proxy.internal',
            'X-Forwarded-Proto': 'https, http',
        },
    ):
        assert get_request_origin() == 'https://ergonosis-extraction-portal.web.app'

    with app.test_request_context(
        '/api/auth/login',
        base_url='https://extraction-portal-xyz.a.run.app',
        headers={'X-Forwarded-Host': 'portal.ergonosis.tech', 'X-Forwarded-Proto': 'https'},
    ):
        assert get_request_origin() == 'https://portal.ergonosis.tech'


def test_get_request_origin_untrusted_host_falls_back_to_primary():
    app = _make_app()
    with app.test_request_context(
        '/api/auth/login',
        base_url='https://evil.example.com',
        headers={'X-Forwarded-Host': 'evil.example.com', 'X-Forwarded-Proto': 'https'},
    ):
        assert get_request_origin() == 'https://portal.ergonosis.tech'


def test_get_request_origin_without_request_context_falls_back_to_primary():
    app = _make_app()
    with app.app_context():
        assert get_request_origin() == 'https://portal.ergonosis.tech'


def test_dynamic_redirect_and_portal_urls():
    app = _make_app()
    with app.test_request_context(
        '/api/auth/login',
        base_url='https://extraction-portal-xyz.a.run.app',
        headers={'X-Forwarded-Host': 'ergonosis-extraction-portal.web.app', 'X-Forwarded-Proto': 'https'},
    ):
        assert sso_redirect_uri() == 'https://ergonosis-extraction-portal.web.app/api/auth/callback'
        assert graph_redirect_uri() == 'https://ergonosis-extraction-portal.web.app/api/msgraph/callback'
        assert safe_post_login_url(None) == 'https://ergonosis-extraction-portal.web.app/connections'
        assert portal_post_connect_url() == 'https://ergonosis-extraction-portal.web.app/connections'
        assert portal_base_url() == 'https://ergonosis-extraction-portal.web.app'


def test_get_request_origin_no_fallback_and_cache_interaction():
    app = _make_app()
    with app.test_request_context(
        '/api/auth/login',
        base_url='https://evil.example.com',
        headers={'X-Forwarded-Host': 'evil.example.com', 'X-Forwarded-Proto': 'https'},
    ):
        assert get_request_origin(fallback_to_primary_origin=False) == ''
        assert get_request_origin() == 'https://portal.ergonosis.tech'
