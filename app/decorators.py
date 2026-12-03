"""Collection of reusable access-control decorators."""
from functools import wraps

from flask import abort
from flask_login import current_user, login_required

from app.constants import Role


def role_required(*roles: Role):
    """Allow the wrapped view only for authenticated users with one of *roles*."""

    def decorator(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            if current_user.role not in roles:
                abort(403)
            return view(*args, **kwargs)

        return wrapped

    return decorator


student_required = role_required(Role.STUDENT)
tpo_required = role_required(Role.TPO)
admin_required = role_required(Role.ADMIN)
staff_required = role_required(Role.TPO, Role.ADMIN)


def dashboard_endpoint(role: Role) -> str:
    """Return the dashboard endpoint for a role."""
    return {
        Role.STUDENT: "student.dashboard",
        Role.TPO: "tpo.dashboard",
        Role.ADMIN: "admin.dashboard",
    }[role]
