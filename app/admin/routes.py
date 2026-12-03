"""Administrator dashboard and account/system management."""
import secrets
import string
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
from flask_login import current_user
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError

from app.admin import bp
from app.admin.forms import AccountEditForm, TpoCreateForm
from app.constants import (
    APPLICATION_STATUS_ORDER,
    ApplicationStatus,
    BRANCHES,
    DriveStatus,
    Role,
)
from app.decorators import admin_required
from app.extensions import db
from app.models import (
    Application,
    BookmarkedQuestion,
    CodingQuestion,
    Company,
    CompletedCodingQuestion,
    Notification,
    PlacementDrive,
    Resume,
    StudentProfile,
    TestAttempt,
    User,
)
from app.models.test import ATTEMPT_COMPLETED, ATTEMPT_EXPIRED


def _temp_password() -> str:
    token = "".join(
        secrets.choice(string.ascii_letters + string.digits) for _ in range(8)
    )
    return f"Tmp1!{token}"


def _monthly_application_counts(months: int = 6):
    today = date.today()
    periods = []
    for offset in range(months - 1, -1, -1):
        year = today.year
        month = today.month - offset
        while month <= 0:
            month += 12
            year -= 1
        periods.append((year, month))
    counts = {period: 0 for period in periods}
    for (applied_at,) in db.session.query(Application.applied_at).all():
        key = (applied_at.year, applied_at.month)
        if key in counts:
            counts[key] += 1
    labels = [
        date(year, month, 1).strftime("%b %Y") for year, month in periods
    ]
    return labels, [counts[period] for period in periods]


def _system_stats():
    selected_students = (
        db.session.query(func.count(func.distinct(Application.student_id)))
        .filter(Application.status == ApplicationStatus.SELECTED)
        .scalar()
        or 0
    )
    status_counts = {
        status: Application.query.filter_by(status=status).count()
        for status in APPLICATION_STATUS_ORDER
    }
    role_counts = {
        role: User.query.filter_by(role=role).count() for role in Role
    }
    drive_counts = {
        status: PlacementDrive.query.filter_by(status=status).count()
        for status in DriveStatus
    }
    branch_counts = dict(
        db.session.query(StudentProfile.branch, func.count(StudentProfile.id))
        .filter(StudentProfile.branch.isnot(None))
        .group_by(StudentProfile.branch)
        .all()
    )
    monthly_labels, monthly_values = _monthly_application_counts()
    return {
        "students": role_counts[Role.STUDENT],
        "tpos": role_counts[Role.TPO],
        "admins": role_counts[Role.ADMIN],
        "companies": Company.query.count(),
        "drives": PlacementDrive.query.count(),
        "applications": Application.query.count(),
        "selected_students": selected_students,
        "attempts": TestAttempt.query.count(),
        "completed_attempts": TestAttempt.query.filter_by(
            status=ATTEMPT_COMPLETED
        ).count(),
        "expired_attempts": TestAttempt.query.filter_by(
            status=ATTEMPT_EXPIRED
        ).count(),
        "coding_questions": CodingQuestion.query.count(),
        "coding_completions": CompletedCodingQuestion.query.count(),
        "bookmarks": BookmarkedQuestion.query.count(),
        "notifications": Notification.query.count(),
        "resumes": Resume.query.count(),
        "status_counts": status_counts,
        "role_counts": role_counts,
        "drive_counts": drive_counts,
        "branch_counts": branch_counts,
        "monthly_labels": monthly_labels,
        "monthly_values": monthly_values,
    }


@bp.get("/dashboard")
@admin_required
def dashboard():
    stats = _system_stats()
    recent_users = User.query.order_by(User.created_at.desc()).limit(6).all()
    recent_applications = (
        Application.query.order_by(Application.applied_at.desc()).limit(8).all()
    )
    recent_attempts = (
        TestAttempt.query.order_by(TestAttempt.started_at.desc()).limit(6).all()
    )
    return render_template(
        "admin/dashboard.html",
        stats=stats,
        recent_users=recent_users,
        recent_applications=recent_applications,
        recent_attempts=recent_attempts,
    )


# ---------------------------------------------------------------------------
# Students
# ---------------------------------------------------------------------------
@bp.get("/students")
@admin_required
def students():
    search = request.args.get("q", "").strip()
    branch = request.args.get("branch", "").strip()
    active = request.args.get("active", "")
    page = request.args.get("page", 1, type=int)

    query = (
        User.query.outerjoin(StudentProfile, StudentProfile.user_id == User.id)
        .filter(User.role == Role.STUDENT)
    )
    if search:
        like = f"%{search}%"
        query = query.filter(
            or_(
                User.full_name.ilike(like),
                User.email.ilike(like),
                StudentProfile.usn.ilike(like),
                StudentProfile.college_name.ilike(like),
            )
        )
    if branch:
        query = query.filter(StudentProfile.branch == branch)
    if active in {"0", "1"}:
        query = query.filter(User.is_active.is_(active == "1"))

    pagination = query.order_by(User.full_name.asc()).paginate(
        page=page, per_page=current_app.config["ITEMS_PER_PAGE"], error_out=False
    )
    return render_template(
        "admin/students.html",
        pagination=pagination,
        students=pagination.items,
        search=search,
        branch=branch,
        active=active,
        branches=BRANCHES,
    )


@bp.get("/students/<int:user_id>")
@admin_required
def student_detail(user_id):
    user = User.query.filter_by(id=user_id, role=Role.STUDENT).first_or_404()
    profile = user.profile
    applications = (
        Application.query.filter_by(student_id=profile.id)
        .order_by(Application.applied_at.desc())
        .all()
        if profile
        else []
    )
    attempts = (
        TestAttempt.query.filter_by(student_id=profile.id)
        .order_by(TestAttempt.started_at.desc())
        .limit(10)
        .all()
        if profile
        else []
    )
    coding_completed = CompletedCodingQuestion.query.filter_by(
        user_id=user.id
    ).count()
    return render_template(
        "admin/student_detail.html",
        user=user,
        profile=profile,
        applications=applications,
        attempts=attempts,
        coding_completed=coding_completed,
    )


@bp.route("/students/<int:user_id>/edit", methods=["GET", "POST"])
@admin_required
def student_edit(user_id):
    user = User.query.filter_by(id=user_id, role=Role.STUDENT).first_or_404()
    form = AccountEditForm(user=user)
    if form.validate_on_submit():
        user.full_name = form.full_name.data
        user.email = form.email.data
        user.is_active = form.is_active.data
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash("This email is already used by another account.", "danger")
        else:
            flash("Student account updated.", "success")
            return redirect(url_for("admin.student_detail", user_id=user.id))
    elif request.method == "GET":
        form.full_name.data = user.full_name
        form.email.data = user.email
        form.is_active.data = user.is_active
    return render_template("admin/account_form.html", form=form, account=user, kind="student")


@bp.post("/students/<int:user_id>/toggle")
@admin_required
def student_toggle(user_id):
    user = User.query.filter_by(id=user_id, role=Role.STUDENT).first_or_404()
    user.is_active = not user.is_active
    db.session.commit()
    flash(
        f"{user.full_name} has been {'activated' if user.is_active else 'deactivated'}.",
        "success",
    )
    return redirect(request.referrer or url_for("admin.students"))


@bp.post("/students/<int:user_id>/reset-password")
@admin_required
def student_reset_password(user_id):
    user = User.query.filter_by(id=user_id, role=Role.STUDENT).first_or_404()
    temporary = _temp_password()
    user.set_password(temporary)
    db.session.commit()
    flash(
        f"Temporary password for {user.full_name}: {temporary} — share it securely; "
        "it will not be shown again.",
        "warning",
    )
    return redirect(url_for("admin.student_detail", user_id=user.id))


# ---------------------------------------------------------------------------
# TPO accounts
# ---------------------------------------------------------------------------
@bp.get("/tpos")
@admin_required
def tpos():
    search = request.args.get("q", "").strip()
    query = User.query.filter_by(role=Role.TPO)
    if search:
        like = f"%{search}%"
        query = query.filter(
            or_(User.full_name.ilike(like), User.email.ilike(like))
        )
    accounts = query.order_by(User.full_name.asc()).all()
    return render_template("admin/tpos.html", tpos=accounts, search=search)


@bp.route("/tpos/new", methods=["GET", "POST"])
@admin_required
def tpo_new():
    form = TpoCreateForm()
    if form.validate_on_submit():
        user = User(
            full_name=form.full_name.data,
            email=form.email.data,
            role=Role.TPO,
            is_active=True,
        )
        user.set_password(form.password.data)
        db.session.add(user)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash("An account with this email already exists.", "danger")
        else:
            flash("TPO account created.", "success")
            return redirect(url_for("admin.tpos"))
    return render_template("admin/tpo_form.html", form=form, account=None)


@bp.route("/tpos/<int:user_id>/edit", methods=["GET", "POST"])
@admin_required
def tpo_edit(user_id):
    user = User.query.filter_by(id=user_id, role=Role.TPO).first_or_404()
    form = AccountEditForm(user=user)
    if form.validate_on_submit():
        user.full_name = form.full_name.data
        user.email = form.email.data
        user.is_active = form.is_active.data
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash("This email is already used by another account.", "danger")
        else:
            flash("TPO account updated.", "success")
            return redirect(url_for("admin.tpos"))
    elif request.method == "GET":
        form.full_name.data = user.full_name
        form.email.data = user.email
        form.is_active.data = user.is_active
    return render_template("admin/account_form.html", form=form, account=user, kind="tpo")


@bp.post("/tpos/<int:user_id>/toggle")
@admin_required
def tpo_toggle(user_id):
    user = User.query.filter_by(id=user_id, role=Role.TPO).first_or_404()
    user.is_active = not user.is_active
    db.session.commit()
    flash(
        f"{user.full_name} has been {'activated' if user.is_active else 'deactivated'}.",
        "success",
    )
    return redirect(request.referrer or url_for("admin.tpos"))


@bp.post("/tpos/<int:user_id>/reset-password")
@admin_required
def tpo_reset_password(user_id):
    user = User.query.filter_by(id=user_id, role=Role.TPO).first_or_404()
    temporary = _temp_password()
    user.set_password(temporary)
    db.session.commit()
    flash(
        f"Temporary password for {user.full_name}: {temporary} — share it securely; "
        "it will not be shown again.",
        "warning",
    )
    return redirect(url_for("admin.tpos"))


# ---------------------------------------------------------------------------
# Test results and statistics
# ---------------------------------------------------------------------------
@bp.get("/test-results")
@admin_required
def test_results():
    search = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip()
    status = request.args.get("status", "").strip()
    page = request.args.get("page", 1, type=int)

    query = (
        TestAttempt.query.join(StudentProfile, TestAttempt.student_id == StudentProfile.id)
        .join(User, StudentProfile.user_id == User.id)
        .join(TestAttempt.test)
    )
    if search:
        like = f"%{search}%"
        query = query.filter(
            or_(
                User.full_name.ilike(like),
                User.email.ilike(like),
                StudentProfile.usn.ilike(like),
            )
        )
    if category:
        from app.models import Test

        query = query.filter(Test.category == category)
    if status in {ATTEMPT_COMPLETED, ATTEMPT_EXPIRED}:
        query = query.filter(TestAttempt.status == status)

    pagination = query.order_by(TestAttempt.started_at.desc()).paginate(
        page=page, per_page=current_app.config["ITEMS_PER_PAGE"], error_out=False
    )
    from app.constants import APTITUDE_CATEGORIES

    return render_template(
        "admin/test_results.html",
        pagination=pagination,
        attempts=pagination.items,
        search=search,
        category=category,
        status=status,
        categories=APTITUDE_CATEGORIES,
        completed_status=ATTEMPT_COMPLETED,
        expired_status=ATTEMPT_EXPIRED,
    )


@bp.get("/statistics")
@admin_required
def statistics():
    stats = _system_stats()
    return render_template("admin/statistics.html", stats=stats)
