"""Student-facing placement drive browsing, eligibility and applications."""
from datetime import date

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user, login_required
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError

from app.constants import ApplicationStatus, BRANCHES, DriveStatus, Role
from app.decorators import student_required
from app.extensions import db
from app.models import Application, ApplicationStatusHistory, Company, PlacementDrive
from app.placements import bp
from app.services.eligibility import (
    evaluate_drive,
    profile_ready_for_application,
)
from app.services.notifications import create_notification


def _published_drive_or_404(drive_id: int) -> PlacementDrive:
    drive = PlacementDrive.query.filter_by(
        id=drive_id, status=DriveStatus.PUBLISHED
    ).first()
    if not drive:
        abort(404)
    return drive


@bp.get("/")
@login_required
def index():
    search = request.args.get("q", "").strip()
    branch = request.args.get("branch", "").strip().upper()
    open_filter = request.args.get("open", "open")
    page = request.args.get("page", 1, type=int)

    query = PlacementDrive.query.join(Company).filter(
        PlacementDrive.status == DriveStatus.PUBLISHED
    )
    if search:
        like = f"%{search}%"
        query = query.filter(
            or_(
                Company.name.ilike(like),
                PlacementDrive.job_role.ilike(like),
                PlacementDrive.location.ilike(like),
            )
        )
    if branch:
        query = query.filter(
            PlacementDrive.branches.any(branch=branch)
        )
    today = date.today()
    if open_filter == "open":
        query = query.filter(
            PlacementDrive.application_open_date <= today,
            PlacementDrive.application_deadline >= today,
        )
    elif open_filter == "upcoming":
        query = query.filter(PlacementDrive.application_open_date > today)
    elif open_filter == "closed":
        query = query.filter(PlacementDrive.application_deadline < today)

    pagination = query.order_by(PlacementDrive.application_deadline.asc()).paginate(
        page=page,
        per_page=current_app.config["ITEMS_PER_PAGE"],
        error_out=False,
    )

    results = {}
    applications = {}
    profile = current_user.profile
    if current_user.role == Role.STUDENT and profile:
        for drive in pagination.items:
            results[drive.id] = evaluate_drive(drive, profile)
        app_rows = Application.query.filter(
            Application.student_id == profile.id,
            Application.drive_id.in_([drive.id for drive in pagination.items]),
        ).all()
        applications = {app.drive_id: app for app in app_rows}

    return render_template(
        "placements/index.html",
        pagination=pagination,
        drives=pagination.items,
        results=results,
        applications=applications,
        search=search,
        branch=branch,
        open_filter=open_filter,
        branches=BRANCHES,
    )


@bp.get("/eligibility-checker")
@student_required
def checker():
    profile = current_user.profile
    if not profile:
        flash("Complete your profile before using the eligibility checker.", "warning")
        return redirect(url_for("student.profile"))
    search = request.args.get("q", "").strip()
    query = PlacementDrive.query.join(Company).filter(
        PlacementDrive.status == DriveStatus.PUBLISHED
    )
    if search:
        like = f"%{search}%"
        query = query.filter(
            or_(Company.name.ilike(like), PlacementDrive.job_role.ilike(like))
        )
    drives = query.order_by(PlacementDrive.application_deadline.asc()).all()
    rows = [{"drive": drive, "result": evaluate_drive(drive, profile)} for drive in drives]
    eligible_count = sum(1 for row in rows if row["result"].eligible)
    return render_template(
        "placements/checker.html",
        rows=rows,
        search=search,
        eligible_count=eligible_count,
        profile=profile,
    )


@bp.get("/<int:drive_id>")
@login_required
def detail(drive_id):
    drive = _published_drive_or_404(drive_id)
    result = None
    application = None
    if current_user.role == Role.STUDENT and current_user.profile:
        result = evaluate_drive(drive, current_user.profile)
        application = Application.query.filter_by(
            drive_id=drive.id, student_id=current_user.profile.id
        ).first()
    return render_template(
        "placements/detail.html",
        drive=drive,
        result=result,
        application=application,
    )


@bp.get("/<int:drive_id>/eligibility")
@student_required
def eligibility(drive_id):
    drive = _published_drive_or_404(drive_id)
    profile = current_user.profile
    if not profile:
        flash("Complete your profile before checking eligibility.", "warning")
        return redirect(url_for("student.profile"))
    result = evaluate_drive(drive, profile)
    application = Application.query.filter_by(
        drive_id=drive.id, student_id=profile.id
    ).first()
    return render_template(
        "placements/eligibility.html",
        drive=drive,
        result=result,
        profile=profile,
        application=application,
    )


@bp.post("/<int:drive_id>/apply")
@student_required
def apply(drive_id):
    drive = _published_drive_or_404(drive_id)
    profile = current_user.profile
    if not profile:
        flash("Complete your profile before applying.", "warning")
        return redirect(url_for("student.profile"))

    today = date.today()
    if not (drive.application_open_date <= today <= drive.application_deadline):
        flash("This drive is not currently accepting applications.", "warning")
        return redirect(url_for("placements.detail", drive_id=drive.id))

    existing = Application.query.filter_by(
        drive_id=drive.id, student_id=profile.id
    ).first()
    if existing:
        flash("You have already applied for this drive.", "info")
        return redirect(url_for("placements.detail", drive_id=drive.id))

    ready, missing = profile_ready_for_application(profile)
    if not ready:
        flash(
            "Complete these profile fields before applying: " + ", ".join(missing) + ".",
            "warning",
        )
        return redirect(url_for("student.profile"))

    result = evaluate_drive(drive, profile)
    if not result.eligible:
        reasons = "; ".join(
            f"{check.label} ({check.required})" for check in result.failed_checks
        )
        flash(f"You are not eligible for this drive: {reasons}.", "danger")
        return redirect(url_for("placements.eligibility", drive_id=drive.id))

    application = Application(
        drive_id=drive.id,
        student_id=profile.id,
        status=ApplicationStatus.APPLIED,
    )
    db.session.add(application)
    db.session.flush()
    db.session.add(
        ApplicationStatusHistory(
            application_id=application.id,
            status=ApplicationStatus.APPLIED,
            remarks="Application submitted through PlacementPro.",
            changed_by_id=current_user.id,
        )
    )
    try:
        create_notification(
            current_user,
            "Application submitted",
            (
                f"Your application for {drive.job_role} at {drive.company.name} "
                "was recorded. Track its status from My Applications."
            ),
            "Application",
            link=f"/student/applications/{application.id}",
        )
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash("You have already applied for this drive.", "info")
        return redirect(url_for("placements.detail", drive_id=drive.id))

    flash("Application submitted successfully. Track it under My Applications.", "success")
    return redirect(url_for("student.application_detail", application_id=application.id))
