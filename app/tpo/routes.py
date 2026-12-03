"""Placement Officer (TPO) dashboard."""
from datetime import date

from flask import Blueprint, render_template
from sqlalchemy import func

from app.constants import ApplicationStatus, DriveStatus, Role
from app.decorators import tpo_required
from app.extensions import db
from app.models import Application, Company, PlacementDrive, TestAttempt, User
from app.services.eligibility import evaluate_drive
from app.tpo import bp


@bp.get("/dashboard")
@tpo_required
def dashboard():
    today = date.today()
    active_drives = (
        PlacementDrive.query.filter(
            PlacementDrive.status == DriveStatus.PUBLISHED,
            PlacementDrive.application_deadline >= today,
        )
        .order_by(PlacementDrive.application_deadline.asc())
        .all()
    )
    student_users = (
        User.query.filter_by(role=Role.STUDENT, is_active=True)
        .order_by(User.full_name)
        .all()
    )

    eligible_ids = set()
    drive_stats = []
    for drive in active_drives:
        count = 0
        for user in student_users:
            if not user.profile:
                continue
            if evaluate_drive(drive, user.profile).eligible:
                eligible_ids.add(user.profile.id)
                count += 1
        drive_stats.append({"drive": drive, "eligible_count": count})

    all_applications = Application.query.all()
    status_counts = {
        status: sum(1 for app in all_applications if app.status == status)
        for status in ApplicationStatus
    }
    selected_students = len(
        {app.student_id for app in all_applications if app.status == ApplicationStatus.SELECTED}
    )

    upcoming = sorted(
        [drive for drive in active_drives],
        key=lambda drive: drive.application_deadline,
    )[:5]

    recent_applications = (
        Application.query.order_by(Application.applied_at.desc()).limit(8).all()
    )

    company_rows = []
    companies = (
        Company.query.join(PlacementDrive).distinct().order_by(Company.name).all()
    )
    for company in companies[:12]:
        total = (
            Application.query.join(PlacementDrive)
            .filter(PlacementDrive.company_id == company.id)
            .count()
        )
        selected = (
            Application.query.join(PlacementDrive)
            .filter(
                PlacementDrive.company_id == company.id,
                Application.status == ApplicationStatus.SELECTED,
            )
            .count()
        )
        company_rows.append(
            {"company": company, "total": total, "selected": selected}
        )

    total_attempts = TestAttempt.query.count()
    avg_score = (
        db.session.query(func.avg(TestAttempt.percentage))
        .filter(TestAttempt.percentage.isnot(None))
        .scalar()
    )

    return render_template(
        "tpo/dashboard.html",
        active_drives=active_drives,
        active_drive_count=len(active_drives),
        eligible_student_count=len(eligible_ids),
        total_students=len(student_users),
        application_count=len(all_applications),
        selected_students=selected_students,
        status_counts=status_counts,
        drive_stats=drive_stats,
        upcoming=upcoming,
        recent_applications=recent_applications,
        company_rows=company_rows,
        total_attempts=total_attempts,
        avg_score=round(float(avg_score), 1) if avg_score is not None else 0,
        total_companies=Company.query.count(),
        total_drives=PlacementDrive.query.count(),
    )
