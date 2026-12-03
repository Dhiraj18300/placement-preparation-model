"""PlacementPro application factory."""
import os
from pathlib import Path

from flask import Flask, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, logout_user
from flask_login.utils import decode_cookie
from flask_wtf.csrf import CSRFError
from markupsafe import Markup, escape

from app.config_loader import get_config
from app.extensions import csrf, db, login_manager, migrate
from app.sessions import PortalSessionInterface, get_current_portal


def create_app(config_name: str | None = None, test_config: dict | None = None) -> Flask:
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(get_config(config_name))
    if test_config:
        app.config.update(test_config)

    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)

    app.session_interface = PortalSessionInterface()
    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)
    login_manager.login_view = "auth.login"
    login_manager.login_message = "Please sign in to continue."
    login_manager.login_message_category = "warning"
    login_manager.session_protection = "strong"

    @login_manager.unauthorized_handler
    def unauthorized():
        portal = get_current_portal()
        if login_manager.login_message:
            flash(login_manager.login_message, login_manager.login_message_category)
        next_url = None
        if request.endpoint not in {"auth.login", "auth.logout", "auth.register"}:
            next_url = request.full_path if request.query_string else request.path
        return redirect(url_for("auth.login", portal=portal, next=next_url))

    # Import models before migrations/CLI access metadata.
    from app import models  # noqa: F401

    _register_blueprints(app)
    _register_error_handlers(app)
    _register_template_helpers(app)
    _register_request_hooks(app)

    from app.cli import register_cli

    register_cli(app)

    return app


def _register_blueprints(app: Flask) -> None:
    from app.admin import bp as admin_bp
    from app.analytics import bp as analytics_bp
    from app.aptitude import bp as aptitude_bp
    from app.auth import bp as auth_bp
    from app.coding import bp as coding_bp
    from app.main import bp as main_bp
    from app.manage import bp as manage_bp
    from app.placements import bp as placements_bp
    from app.student import bp as student_bp
    from app.tpo import bp as tpo_bp

    for blueprint in (
        main_bp,
        auth_bp,
        student_bp,
        placements_bp,
        aptitude_bp,
        coding_bp,
        analytics_bp,
        tpo_bp,
        admin_bp,
        manage_bp,
    ):
        app.register_blueprint(blueprint)


def _register_error_handlers(app: Flask) -> None:
    @app.errorhandler(403)
    def forbidden(error):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(413)
    def too_large(error):
        limit = app.config["MAX_CONTENT_LENGTH"] // (1024 * 1024)
        flash(f"The uploaded file is too large. Maximum size is {limit} MB.", "danger")
        return (
            render_template(
                "errors/400.html",
                message=f"Upload too large. Maximum file size is {limit} MB.",
            ),
            413,
        )

    @app.errorhandler(CSRFError)
    def csrf_error(error):
        return (
            render_template(
                "errors/400.html",
                message="Your session or form token expired. Please go back, refresh and try again.",
            ),
            400,
        )

    @app.errorhandler(500)
    def server_error(error):
        db.session.rollback()
        app.logger.exception("Internal server error")
        return render_template("errors/500.html"), 500


def _register_template_helpers(app: Flask) -> None:
    from app.constants import ApplicationStatus, DriveStatus, Role
    from app.decorators import dashboard_endpoint
    from app.models import Notification

    @app.context_processor
    def inject_globals():
        unread = 0
        dashboard_url = url_for("main.index")
        if current_user.is_authenticated:
            unread = Notification.query.filter_by(
                user_id=current_user.id, is_read=False
            ).count()
            dashboard_url = url_for(dashboard_endpoint(current_user.role))
        return {
            "app_name": app.config["APP_NAME"],
            "unread_notifications": unread,
            "current_portal": get_current_portal(),
            "dashboard_url": dashboard_url,
            "Role": Role,
            "DriveStatus": DriveStatus,
            "ApplicationStatus": ApplicationStatus,
            "current_year": __import__("datetime").datetime.now().year,
        }

    @app.template_filter("datefmt")
    def datefmt(value, default="—"):
        if not value:
            return default
        return value.strftime("%d %b %Y")

    @app.template_filter("datetimefmt")
    def datetimefmt(value, default="—"):
        if not value:
            return default
        return value.strftime("%d %b %Y, %I:%M %p")

    @app.template_filter("initials")
    def initials(value):
        if not value:
            return "?"
        parts = [part for part in value.split() if part]
        return "".join(part[0].upper() for part in parts[:2]) or "?"

    @app.template_filter("nl2br")
    def nl2br(value):
        if not value:
            return ""
        return Markup("<br>".join(escape(str(value)).splitlines()))

    def app_status_class(status):
        value = status.value if hasattr(status, "value") else str(status)
        return {
            "Applied": "info",
            "Shortlisted": "primary",
            "Aptitude Test": "purple",
            "Technical Interview": "teal",
            "HR Interview": "warning",
            "Selected": "success",
            "Rejected": "danger",
        }.get(value, "secondary")

    def drive_status_class(status):
        value = status.value if hasattr(status, "value") else str(status)
        return {
            "Draft": "secondary",
            "Published": "success",
            "Closed": "danger",
        }.get(value, "secondary")

    def url_for_page(page):
        args = request.args.to_dict(flat=True)
        args["page"] = page
        return url_for(request.endpoint, **(request.view_args or {}), **args)

    app.jinja_env.globals.update(
        app_status_class=app_status_class,
        drive_status_class=drive_status_class,
        url_for_page=url_for_page,
    )
    app.jinja_env.globals["min"] = min
    app.jinja_env.globals["max"] = max


def _register_request_hooks(app: Flask) -> None:
    @app.before_request
    def block_inactive_users():
        if (
            current_user.is_authenticated
            and not current_user.is_active
            and request.endpoint != "static"
        ):
            logout_user()
            flash("Your account has been deactivated. Contact the administrator.", "danger")
            return redirect(url_for("auth.login", portal=get_current_portal()))
        return None

    @app.after_request
    def clear_legacy_remember_cookie(response):
        # Older builds offered "Keep me signed in". Remove that shared cookie
        # so it cannot restore a login into the wrong workspace. Only delete it
        # when the signature belongs to this app.
        legacy_cookie = request.cookies.get("remember_token")
        if legacy_cookie and decode_cookie(legacy_cookie) is not None:
            response.delete_cookie("remember_token", path="/")
        return response

    @app.after_request
    def security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )
        return response
