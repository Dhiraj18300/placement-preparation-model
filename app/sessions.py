"""Independent browser sessions for the student and staff workspaces.

A single Flask session can only hold one signed-in user. Keeping a separate
signed cookie per portal lets a student and a placement officer stay signed in
at the same time in one browser, which is useful when demonstrating both sides
of the portal in two tabs.

The cookie is selected from the request path. Routes that are intentionally
shared by both roles (the staff view of a student's resume or test result, and
the login/logout pages) accept an explicit ``portal`` query parameter.
"""
from __future__ import annotations

import re
from urllib.parse import parse_qs, urlparse

from flask import has_request_context, request
from flask.sessions import SecureCookieSessionInterface
from itsdangerous import BadSignature

STUDENT_PORTAL = "student"
STAFF_PORTAL = "staff"
PORTALS = (STUDENT_PORTAL, STAFF_PORTAL)
DEFAULT_PORTAL = STUDENT_PORTAL

_PORTAL_ENV_KEY = "placementpro.portal"
_COOKIE_ENV_KEY = "placementpro.session_cookie"

_STAFF_PREFIXES = ("/admin", "/tpo", "/manage")
_STUDENT_PREFIXES = ("/student", "/placements", "/aptitude", "/coding", "/analytics")
_RESUME_DOWNLOAD_RE = re.compile(r"^/student/resume/\d+/download$")


def normalize_portal(value: str | None) -> str | None:
    """Return *value* when it names a known portal, otherwise ``None``."""
    return value if value in PORTALS else None


def portal_for_path(path: str) -> str | None:
    """Return the portal that owns *path*, or ``None`` for shared/public pages."""
    for prefix in _STAFF_PREFIXES:
        if path == prefix or path.startswith(prefix + "/"):
            return STAFF_PORTAL
    for prefix in _STUDENT_PREFIXES:
        if path == prefix or path.startswith(prefix + "/"):
            return STUDENT_PORTAL
    return None


def portal_overrides_path(path: str) -> bool:
    """Whether ``?portal=`` may switch the session for this path."""
    if path in {"/auth/login", "/auth/logout"}:
        return True
    if path.startswith("/aptitude/result/"):
        return True
    return bool(_RESUME_DOWNLOAD_RE.match(path))


def portal_for_url(target: str | None) -> str | None:
    """Best-effort portal for a local redirect target."""
    if not target:
        return None
    parsed = urlparse(target)
    if parsed.scheme or parsed.netloc:
        return None
    explicit = normalize_portal(parse_qs(parsed.query).get("portal", [None])[0])
    if explicit:
        return explicit
    return portal_for_path(parsed.path)


def _cookie_has_user(app, req, portal: str) -> bool:
    """Whether *req* carries a decodable signed session for *portal*."""
    value = req.cookies.get(session_cookie_name(app, portal))
    if not value:
        return False
    serializer = SecureCookieSessionInterface().get_signing_serializer(app)
    if serializer is None:
        return False
    try:
        data = serializer.loads(
            value, max_age=int(app.permanent_session_lifetime.total_seconds())
        )
    except BadSignature:
        return False
    return bool(data.get("_user_id"))


def select_portal(app, req) -> str:
    """Choose the session cookie that should serve *req*."""
    explicit = normalize_portal(req.args.get("portal"))
    if explicit and portal_overrides_path(req.path):
        return explicit
    path_portal = portal_for_path(req.path)
    if path_portal:
        return path_portal
    # On shared/public pages prefer the only workspace that is signed in. When
    # both are active, the student workspace is the neutral default.
    if _cookie_has_user(app, req, STUDENT_PORTAL):
        return STUDENT_PORTAL
    if _cookie_has_user(app, req, STAFF_PORTAL):
        return STAFF_PORTAL
    return DEFAULT_PORTAL


def session_cookie_name(app, portal: str) -> str:
    """Build the signed-cookie name for one portal."""
    base = app.config.get("SESSION_COOKIE_NAME") or "session"
    return f"{base}_{portal}"


def get_current_portal() -> str:
    """Return the portal selected for the active request."""
    if has_request_context():
        return request.environ.get(_PORTAL_ENV_KEY, DEFAULT_PORTAL)
    return DEFAULT_PORTAL


class PortalSessionInterface(SecureCookieSessionInterface):
    """Flask session interface that reads and writes one cookie per portal."""

    def open_session(self, app, request):
        portal = select_portal(app, request)
        request.environ[_PORTAL_ENV_KEY] = portal
        request.environ[_COOKIE_ENV_KEY] = session_cookie_name(app, portal)
        return super().open_session(app, request)

    def get_cookie_name(self, app):
        if has_request_context():
            name = request.environ.get(_COOKIE_ENV_KEY)
            if name:
                return name
        return super().get_cookie_name(app)
