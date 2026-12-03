"""Public landing page and health endpoint."""
from flask import Blueprint, jsonify, redirect, render_template, url_for
from flask_login import current_user
from sqlalchemy import func

from app.constants import ApplicationStatus, DriveStatus, Role
from app.decorators import dashboard_endpoint
from app.extensions import db
from app.models import Application, Company, PlacementDrive, User

bp = Blueprint("main", __name__)


@bp.get("/")
def index():
    if current_user.is_authenticated:
        return redirect(url_for(dashboard_endpoint(current_user.role)))

    stats = {
        "students": User.query.filter_by(role=Role.STUDENT, is_active=True).count(),
        "companies": Company.query.count(),
        "drives": PlacementDrive.query.filter_by(status=DriveStatus.PUBLISHED).count(),
        "selections": Application.query.filter_by(
            status=ApplicationStatus.SELECTED
        ).count(),
    }
    featured = (
        PlacementDrive.query.filter_by(status=DriveStatus.PUBLISHED)
        .order_by(PlacementDrive.application_deadline.asc())
        .limit(3)
        .all()
    )
    return render_template("main/index.html", stats=stats, featured_drives=featured)


@bp.get("/health")
def health():
    try:
        db.session.execute(db.select(func.now()))
        database = "ok"
    except Exception:  # pragma: no cover - only used operationally
        database = "unavailable"
    return jsonify({"status": "ok", "database": database})
