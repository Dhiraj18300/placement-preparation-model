"""Student-facing profile, resume, application and notification pages."""
from datetime import date
from pathlib import Path

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    send_from_directory,
    url_for,
)
from flask_login import current_user, login_required

from app.constants import ApplicationStatus, DriveStatus, Role
from app.decorators import student_required
from app.extensions import db
from app.models import (
    Application,
    Notification,
    PlacementDrive,
    StudentProfile,
    StudentSkill,
    TestAttempt,
)
from app.models.test import ATTEMPT_COMPLETED
from app.services.eligibility import evaluate_drive
from app.services.notifications import mark_all_read, mark_read
from app.services.readiness import get_readiness, test_statistics
from app.services.resumes import ResumeValidationError, delete_resume, save_resume
from app.student import bp
from app.student.forms import ProfileForm, ResumeUploadForm
from app.utils import parse_skill_list, safe_redirect_target


def _profile() -> StudentProfile:
    profile = current_user.profile
    if profile is None:
        profile = StudentProfile(user_id=current_user.id)
        db.session.add(profile)
        db.session.commit()
    return profile


def _open_drives():
    today = date.today()
    return (
        PlacementDrive.query.filter(
            PlacementDrive.status == DriveStatus.PUBLISHED,
            PlacementDrive.application_open_date <= today,
            PlacementDrive.application_deadline >= today,
        )
        .order_by(PlacementDrive.application_deadline.asc())
        .all()
    )


@bp.get("/dashboard")
@student_required
def dashboard():
    profile = _profile()
    readiness = get_readiness(profile)
    stats = test_statistics(profile)

    applications = (
        Application.query.filter_by(student_id=profile.id)
        .order_by(Application.applied_at.desc())
        .all()
    )
    selected_count = sum(
        1 for app in applications if app.status == ApplicationStatus.SELECTED
    )

    drive_results = [
        (drive, evaluate_drive(drive, profile)) for drive in _open_drives()
    ]
    eligible_drives = [item for item in drive_results if item[1].eligible]

    recent_attempts = (
        TestAttempt.query.filter_by(student_id=profile.id, status=ATTEMPT_COMPLETED)
        .order_by(TestAttempt.submitted_at.desc())
        .limit(5)
        .all()
    )
    recent_notifications = (
        Notification.query.filter_by(user_id=current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(5)
        .all()
    )
    profile_ready = profile.profile_completion

    return render_template(
        "student/dashboard.html",
        profile=profile,
        readiness=readiness,
        test_stats=stats,
        application_count=len(applications),
        selected_count=selected_count,
        eligible_drives=eligible_drives[:4],
        eligible_count=len(eligible_drives),
        open_drive_count=len(drive_results),
        recent_attempts=recent_attempts,
        notifications=recent_notifications,
        profile_completion=profile_ready,
        applications=applications[:4],
    )


@bp.route("/profile", methods=["GET", "POST"])
@student_required
def profile():
    student = _profile()
    form = ProfileForm(profile=student)

    if form.validate_on_submit():
        current_user.full_name = form.full_name.data
        current_user.email = form.email.data

        student.phone = (form.phone.data or "").strip() or None
        student.college_name = (form.college_name.data or "").strip() or None
        student.usn = (form.usn.data or "").strip() or None
        student.branch = form.branch.data or None
        student.cgpa = form.cgpa.data
        student.tenth_percentage = form.tenth_percentage.data
        student.twelfth_percentage = form.twelfth_percentage.data
        student.graduation_year = form.graduation_year.data
        student.active_backlogs = form.active_backlogs.data
        student.previous_backlogs = form.previous_backlogs.data

        StudentSkill.query.filter_by(profile_id=student.id).delete(
            synchronize_session=False
        )
        db.session.flush()
        for name in parse_skill_list(form.technical_skills.data):
            db.session.add(
                StudentSkill(profile_id=student.id, name=name, category="Technical")
            )
        for name in parse_skill_list(form.programming_languages.data):
            db.session.add(
                StudentSkill(profile_id=student.id, name=name, category="Programming")
            )
        db.session.commit()
        flash("Profile updated successfully.", "success")
        return redirect(url_for("student.profile"))

    if request.method == "GET":
        form.full_name.data = current_user.full_name
        form.email.data = current_user.email
        form.phone.data = student.phone
        form.college_name.data = student.college_name
        form.usn.data = student.usn
        form.branch.data = student.branch or ""
        form.cgpa.data = student.cgpa
        form.tenth_percentage.data = student.tenth_percentage
        form.twelfth_percentage.data = student.twelfth_percentage
        form.graduation_year.data = student.graduation_year
        form.active_backlogs.data = student.active_backlogs
        form.previous_backlogs.data = student.previous_backlogs
        form.technical_skills.data = ", ".join(student.technical_skills)
        form.programming_languages.data = ", ".join(student.programming_languages)

    return render_template("student/profile.html", form=form, profile=student)


@bp.route("/resume", methods=["GET", "POST"])
@student_required
def resume():
    student = _profile()
    form = ResumeUploadForm()
    if form.validate_on_submit():
        try:
            save_resume(form.resume.data, student)
            db.session.commit()
        except ResumeValidationError as exc:
            db.session.rollback()
            flash(str(exc), "danger")
        except Exception:
            db.session.rollback()
            current_app.logger.exception("Resume upload failed")
            flash("The resume could not be uploaded. Please try again.", "danger")
        else:
            flash("Resume uploaded successfully.", "success")
            return redirect(url_for("student.resume"))

    resumes = (
        student.resumes
        if student.resumes
        else []
    )
    resumes = sorted(resumes, key=lambda item: item.uploaded_at, reverse=True)
    return render_template("student/resume.html", form=form, profile=student, resumes=resumes)


@bp.post("/resume/<int:resume_id>/delete")
@student_required
def delete_resume_route(resume_id):
    student = _profile()
    resume_record = next((r for r in student.resumes if r.id == resume_id), None)
    if not resume_record:
        abort(404)
    delete_resume(resume_record)
    db.session.commit()
    flash("Resume deleted. Upload a new resume to keep applying.", "info")
    return redirect(url_for("student.resume"))


@bp.get("/resume/<int:resume_id>/download")
@login_required
def download_resume(resume_id):
    """Authorised resume access: owner, TPO or admin only."""
    from app.models import Resume

    resume_record = db.session.get(Resume, resume_id)
    if not resume_record:
        abort(404)
    owner = resume_record.student_profile.user
    if current_user.id != owner.id and current_user.role not in {Role.TPO, Role.ADMIN}:
        abort(403)

    path = Path(current_app.config["UPLOAD_FOLDER"]) / resume_record.stored_filename
    if not path.exists():
        flash("The resume file is missing on the server. Ask the student to re-upload.", "warning")
        return redirect(url_for("student.resume"))

    preview = request.args.get("preview") == "1"
    as_attachment = not (preview and resume_record.mime_type == "application/pdf")
    return send_from_directory(
        current_app.config["UPLOAD_FOLDER"],
        resume_record.stored_filename,
        as_attachment=as_attachment,
        download_name=resume_record.original_filename,
        mimetype=resume_record.mime_type,
    )


@bp.get("/applications")
@student_required
def applications():
    student = _profile()
    apps = (
        Application.query.filter_by(student_id=student.id)
        .order_by(Application.applied_at.desc())
        .all()
    )
    counts = {
        status: sum(1 for app in apps if app.status == status)
        for status in ApplicationStatus
    }
    return render_template(
        "student/applications.html", applications=apps, counts=counts
    )


@bp.get("/applications/<int:application_id>")
@student_required
def application_detail(application_id):
    student = _profile()
    application = Application.query.filter_by(
        id=application_id, student_id=student.id
    ).first_or_404()
    return render_template("student/application_detail.html", application=application)


@bp.get("/notifications")
@student_required
def notifications():
    items = (
        Notification.query.filter_by(user_id=current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(100)
        .all()
    )
    return render_template("student/notifications.html", notifications=items)


@bp.post("/notifications/<int:notification_id>/read")
@student_required
def read_notification(notification_id):
    notification = Notification.query.filter_by(
        id=notification_id, user_id=current_user.id
    ).first_or_404()
    mark_read(notification)
    db.session.commit()
    return redirect(url_for("student.notifications"))


@bp.get("/notifications/<int:notification_id>/open")
@student_required
def open_notification(notification_id):
    notification = Notification.query.filter_by(
        id=notification_id, user_id=current_user.id
    ).first_or_404()
    mark_read(notification)
    db.session.commit()
    return redirect(
        safe_redirect_target(notification.link, url_for("student.notifications"))
    )


@bp.post("/notifications/read-all")
@student_required
def read_all_notifications():
    count = mark_all_read(current_user.id)
    flash(f"{count} notification{'s' if count != 1 else ''} marked as read.", "success")
    return redirect(url_for("student.notifications"))
