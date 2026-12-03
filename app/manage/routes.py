"""Shared TPO/Admin management screens.

Both staff roles use these routes; role-specific dashboards live in the
``tpo`` and ``admin`` blueprints. Every destructive action is permission
checked and CSRF protected.
"""
import csv
import io
from datetime import date, timedelta

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    url_for,
    Response,
)
from flask_login import current_user
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError

from app.constants import (
    APPLICATION_STATUS_ORDER,
    ApplicationStatus,
    BRANCHES,
    CODING_TOPICS,
    DIFFICULTIES,
    DriveStatus,
    Role,
)
from app.decorators import staff_required
from app.extensions import db
from app.manage import bp
from app.manage.forms import (
    ApplicationStatusForm,
    AptitudeQuestionForm,
    CodingQuestionForm,
    CompanyForm,
    DriveForm,
    NotificationForm,
    TestForm,
)
from app.models import (
    Application,
    ApplicationStatusHistory,
    AptitudeQuestion,
    BookmarkedQuestion,
    CodingQuestion,
    Company,
    CompletedCodingQuestion,
    EligibleBranch,
    EligibilityCriteria,
    Notification,
    PlacementDrive,
    RequiredSkill,
    StudentAnswer,
    StudentProfile,
    Test,
    TestAttempt,
    TestQuestion,
    User,
)
from app.services.eligibility import evaluate_drive
from app.services.notifications import (
    create_notification,
    mark_all_read,
    notify_application_status,
    notify_drive_published,
    notify_new_coding_question,
    notify_new_test,
    notify_users,
    send_deadline_reminders,
)


# ---------------------------------------------------------------------------
# Companies
# ---------------------------------------------------------------------------
@bp.get("/companies")
@staff_required
def companies():
    search = request.args.get("q", "").strip()
    page = request.args.get("page", 1, type=int)
    query = Company.query
    if search:
        like = f"%{search}%"
        query = query.filter(
            or_(
                Company.name.ilike(like),
                Company.industry.ilike(like),
                Company.description.ilike(like),
            )
        )
    pagination = query.order_by(Company.name.asc()).paginate(
        page=page, per_page=current_app.config["ITEMS_PER_PAGE"], error_out=False
    )
    return render_template(
        "manage/companies.html", pagination=pagination, companies=pagination.items, search=search
    )


@bp.route("/companies/new", methods=["GET", "POST"])
@staff_required
def company_new():
    form = CompanyForm()
    if form.validate_on_submit():
        company = Company(
            name=form.name.data,
            industry=(form.industry.data or "").strip() or None,
            website=(form.website.data or "").strip() or None,
            description=(form.description.data or "").strip() or None,
        )
        db.session.add(company)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash("A company with this name already exists.", "danger")
        else:
            flash("Company created successfully.", "success")
            return redirect(url_for("manage.companies"))
    return render_template("manage/company_form.html", form=form, company=None)


@bp.route("/companies/<int:company_id>/edit", methods=["GET", "POST"])
@staff_required
def company_edit(company_id):
    company = db.get_or_404(Company, company_id)
    form = CompanyForm(current_company_id=company.id)
    if form.validate_on_submit():
        company.name = form.name.data
        company.industry = (form.industry.data or "").strip() or None
        company.website = (form.website.data or "").strip() or None
        company.description = (form.description.data or "").strip() or None
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash("A company with this name already exists.", "danger")
        else:
            flash("Company updated successfully.", "success")
            return redirect(url_for("manage.companies"))
    elif request.method == "GET":
        form.name.data = company.name
        form.industry.data = company.industry
        form.website.data = company.website
        form.description.data = company.description
    return render_template("manage/company_form.html", form=form, company=company)


@bp.post("/companies/<int:company_id>/delete")
@staff_required
def company_delete(company_id):
    company = db.get_or_404(Company, company_id)
    if company.drives:
        flash("This company has placement drives and cannot be deleted. Remove its drives first.", "warning")
        return redirect(url_for("manage.companies"))
    db.session.delete(company)
    db.session.commit()
    flash("Company deleted.", "success")
    return redirect(url_for("manage.companies"))


# ---------------------------------------------------------------------------
# Placement drives
# ---------------------------------------------------------------------------
@bp.get("/drives")
@staff_required
def drives():
    search = request.args.get("q", "").strip()
    status_filter = request.args.get("status", "").strip()
    company_id = request.args.get("company_id", type=int)
    page = request.args.get("page", 1, type=int)

    query = PlacementDrive.query.join(Company)
    if search:
        like = f"%{search}%"
        query = query.filter(
            or_(
                Company.name.ilike(like),
                PlacementDrive.job_role.ilike(like),
                PlacementDrive.location.ilike(like),
            )
        )
    if status_filter in {status.value for status in DriveStatus}:
        query = query.filter(PlacementDrive.status == DriveStatus(status_filter))
    if company_id:
        query = query.filter(PlacementDrive.company_id == company_id)

    pagination = query.order_by(PlacementDrive.created_at.desc()).paginate(
        page=page, per_page=current_app.config["ITEMS_PER_PAGE"], error_out=False
    )
    return render_template(
        "manage/drives.html",
        pagination=pagination,
        drives=pagination.items,
        search=search,
        status_filter=status_filter,
        company_id=company_id,
        companies=Company.query.order_by(Company.name).all(),
        statuses=list(DriveStatus),
        today=date.today(),
    )


def _populate_drive_form(form: DriveForm, drive: PlacementDrive):
    form.company_id.data = drive.company_id
    form.job_role.data = drive.job_role
    form.package_lpa.data = drive.package_lpa
    form.location.data = drive.location
    form.openings.data = drive.openings
    form.job_description.data = drive.job_description
    form.status.data = drive.status.value
    form.application_open_date.data = drive.application_open_date
    form.application_deadline.data = drive.application_deadline
    form.branches.data = drive.branch_names
    form.required_skills.data = ", ".join(drive.required_skill_names)
    criteria = drive.eligibility
    if criteria:
        form.min_cgpa.data = criteria.min_cgpa
        form.max_active_backlogs.data = criteria.max_active_backlogs
        form.max_previous_backlogs.data = criteria.max_previous_backlogs
        form.min_tenth_percentage.data = criteria.min_tenth_percentage
        form.min_twelfth_percentage.data = criteria.min_twelfth_percentage
        form.graduation_year.data = criteria.graduation_year


def _save_drive(form: DriveForm, drive: PlacementDrive | None) -> PlacementDrive:
    company = db.session.get(Company, form.company_id.data)
    if not company:
        raise ValueError("Selected company no longer exists.")

    is_new = drive is None
    if is_new:
        drive = PlacementDrive(created_by_id=current_user.id)
        db.session.add(drive)
    old_status = drive.status if not is_new else None

    drive.company = company
    drive.job_role = form.job_role.data
    drive.package_lpa = form.package_lpa.data
    drive.location = (form.location.data or "").strip() or None
    drive.openings = form.openings.data
    drive.job_description = (form.job_description.data or "").strip() or None
    drive.status = DriveStatus(form.status.data)
    drive.application_open_date = form.application_open_date.data
    drive.application_deadline = form.application_deadline.data
    db.session.flush()

    criteria = drive.eligibility
    if criteria is None:
        criteria = EligibilityCriteria()
        drive.eligibility = criteria
    criteria.min_cgpa = form.min_cgpa.data
    criteria.max_active_backlogs = form.max_active_backlogs.data
    criteria.max_previous_backlogs = form.max_previous_backlogs.data
    criteria.min_tenth_percentage = form.min_tenth_percentage.data
    criteria.min_twelfth_percentage = form.min_twelfth_percentage.data
    criteria.graduation_year = form.graduation_year.data

    # Clear children and flush deletions before inserting replacements so
    # unique constraints are never violated during an edit.
    drive.branches.clear()
    drive.required_skills.clear()
    db.session.flush()
    for branch in sorted(set(form.branches.data)):
        drive.branches.append(EligibleBranch(branch=branch))
    skills = []
    for raw in (form.required_skills.data or "").replace(";", ",").split(","):
        skill = " ".join(raw.strip().split())
        if skill and skill.lower() not in {s.lower() for s in skills}:
            skills.append(skill)
    for skill in skills[:30]:
        drive.required_skills.append(RequiredSkill(skill_name=skill[:80]))

    db.session.flush()
    if (
        not is_new
        and old_status != DriveStatus.PUBLISHED
        and drive.status == DriveStatus.PUBLISHED
    ) or (is_new and drive.status == DriveStatus.PUBLISHED):
        notify_drive_published(drive)

    db.session.commit()
    return drive


@bp.route("/drives/new", methods=["GET", "POST"])
@staff_required
def drive_new():
    if not Company.query.first():
        flash("Create a company before adding a placement drive.", "warning")
        return redirect(url_for("manage.company_new"))
    form = DriveForm()
    form.company_id.choices = [
        (company.id, company.name) for company in Company.query.order_by(Company.name).all()
    ]
    if form.validate_on_submit():
        try:
            drive = _save_drive(form, None)
        except (ValueError, IntegrityError) as exc:
            db.session.rollback()
            flash(f"Drive could not be saved: {exc}", "danger")
        else:
            flash("Placement drive created successfully.", "success")
            return redirect(url_for("manage.drives"))
    elif request.method == "GET":
        form.application_open_date.data = date.today()
        form.application_deadline.data = date.today() + timedelta(days=30)
        form.status.data = DriveStatus.DRAFT.value
    return render_template("manage/drive_form.html", form=form, drive=None, companies=Company.query.all())


@bp.route("/drives/<int:drive_id>/edit", methods=["GET", "POST"])
@staff_required
def drive_edit(drive_id):
    drive = db.get_or_404(PlacementDrive, drive_id)
    form = DriveForm()
    form.company_id.choices = [
        (company.id, company.name) for company in Company.query.order_by(Company.name).all()
    ]
    if form.validate_on_submit():
        try:
            _save_drive(form, drive)
        except (ValueError, IntegrityError) as exc:
            db.session.rollback()
            flash(f"Drive could not be saved: {exc}", "danger")
        else:
            flash("Placement drive updated successfully.", "success")
            return redirect(url_for("manage.drives"))
    elif request.method == "GET":
        _populate_drive_form(form, drive)
    return render_template(
        "manage/drive_form.html", form=form, drive=drive, companies=Company.query.all()
    )


@bp.post("/drives/<int:drive_id>/delete")
@staff_required
def drive_delete(drive_id):
    drive = db.get_or_404(PlacementDrive, drive_id)
    if drive.applications:
        flash(
            "This drive already has applications and cannot be deleted. Close it instead to preserve history.",
            "warning",
        )
        return redirect(url_for("manage.drives"))
    db.session.delete(drive)
    db.session.commit()
    flash("Placement drive deleted.", "success")
    return redirect(url_for("manage.drives"))


@bp.post("/drives/<int:drive_id>/status")
@staff_required
def drive_status(drive_id):
    drive = db.get_or_404(PlacementDrive, drive_id)
    action = request.form.get("action", "")
    if action == "publish":
        if drive.application_deadline < date.today():
            flash("Cannot publish a drive whose deadline has already passed.", "warning")
            return redirect(url_for("manage.drives"))
        was_published = drive.status == DriveStatus.PUBLISHED
        drive.status = DriveStatus.PUBLISHED
        if not was_published:
            notify_drive_published(drive)
        flash("Drive published. Eligible students were notified.", "success")
    elif action == "close":
        drive.status = DriveStatus.CLOSED
        flash("Drive closed.", "info")
    elif action == "draft":
        drive.status = DriveStatus.DRAFT
        flash("Drive moved back to draft.", "info")
    else:
        abort(400)
    db.session.commit()
    return redirect(request.referrer or url_for("manage.drives"))


@bp.get("/drives/<int:drive_id>/eligible-students")
@staff_required
def drive_eligible_students(drive_id):
    drive = db.get_or_404(PlacementDrive, drive_id)
    branch_filter = request.args.get("branch", "").strip().upper()
    search = request.args.get("q", "").strip().lower()
    students = (
        User.query.filter_by(role=Role.STUDENT, is_active=True)
        .join(StudentProfile, StudentProfile.user_id == User.id)
        .order_by(User.full_name.asc())
        .all()
    )
    rows = []
    for user in students:
        profile = user.profile
        if not profile:
            continue
        if branch_filter and profile.branch != branch_filter:
            continue
        if search and search not in (
            f"{user.full_name} {user.email} {profile.usn or ''}".lower()
        ):
            continue
        rows.append(
            {
                "student": profile,
                "result": evaluate_drive(drive, profile),
            }
        )
    rows.sort(key=lambda row: (not row["result"].eligible, row["student"].user.full_name))
    eligible_count = sum(1 for row in rows if row["result"].eligible)
    return render_template(
        "manage/drive_eligible_students.html",
        drive=drive,
        rows=rows,
        eligible_count=eligible_count,
        branch_filter=branch_filter,
        search=search,
        branches=BRANCHES,
    )


@bp.get("/students")
@staff_required
def students():
    search = request.args.get("q", "").strip()
    branch = request.args.get("branch", "").strip().upper()
    page = request.args.get("page", 1, type=int)

    query = StudentProfile.query.join(User, StudentProfile.user_id == User.id).filter(
        User.role == Role.STUDENT, User.is_active.is_(True)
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
    pagination = query.order_by(User.full_name.asc()).paginate(
        page=page, per_page=current_app.config["ITEMS_PER_PAGE"], error_out=False
    )
    return render_template(
        "manage/students.html",
        pagination=pagination,
        students=pagination.items,
        search=search,
        branch=branch,
        branches=BRANCHES,
    )


@bp.get("/students/<int:profile_id>")
@staff_required
def student_profile(profile_id):
    profile = db.get_or_404(StudentProfile, profile_id)
    applications = (
        Application.query.filter_by(student_id=profile.id)
        .order_by(Application.applied_at.desc())
        .all()
    )
    attempts = (
        TestAttempt.query.filter_by(student_id=profile.id)
        .order_by(TestAttempt.started_at.desc())
        .limit(10)
        .all()
    )
    coding_completed = CompletedCodingQuestion.query.filter_by(
        user_id=profile.user_id
    ).count()
    return render_template(
        "manage/student_profile.html",
        profile=profile,
        applications=applications,
        attempts=attempts,
        coding_completed=coding_completed,
    )


# ---------------------------------------------------------------------------
# Applications
# ---------------------------------------------------------------------------
def _application_query():
    query = (
        Application.query.join(StudentProfile, Application.student_id == StudentProfile.id)
        .join(User, StudentProfile.user_id == User.id)
        .join(PlacementDrive, Application.drive_id == PlacementDrive.id)
        .join(Company, PlacementDrive.company_id == Company.id)
    )
    search = request.args.get("q", "").strip()
    status_filter = request.args.get("status", "").strip()
    drive_id = request.args.get("drive_id", type=int)
    if search:
        like = f"%{search}%"
        query = query.filter(
            or_(
                User.full_name.ilike(like),
                User.email.ilike(like),
                StudentProfile.usn.ilike(like),
                Company.name.ilike(like),
                PlacementDrive.job_role.ilike(like),
            )
        )
    if status_filter in {status.value for status in ApplicationStatus}:
        query = query.filter(Application.status == ApplicationStatus(status_filter))
    if drive_id:
        query = query.filter(Application.drive_id == drive_id)
    return query


@bp.get("/applications")
@staff_required
def applications():
    page = request.args.get("page", 1, type=int)
    query = _application_query()
    pagination = query.order_by(Application.applied_at.desc()).paginate(
        page=page, per_page=current_app.config["ITEMS_PER_PAGE"], error_out=False
    )
    status_counts = {
        status: Application.query.filter_by(status=status).count()
        for status in APPLICATION_STATUS_ORDER
    }
    return render_template(
        "manage/applications.html",
        pagination=pagination,
        applications=pagination.items,
        statuses=APPLICATION_STATUS_ORDER,
        status_filter=request.args.get("status", ""),
        drive_id=request.args.get("drive_id", type=int),
        search=request.args.get("q", ""),
        status_counts=status_counts,
        drives=PlacementDrive.query.order_by(PlacementDrive.created_at.desc()).all(),
    )


@bp.get("/applications/export")
@staff_required
def applications_export():
    query = _application_query().order_by(Application.applied_at.desc())
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "Application ID",
            "Student",
            "Email",
            "USN",
            "Branch",
            "CGPA",
            "Company",
            "Job role",
            "Package (LPA)",
            "Status",
            "Applied on",
            "Last updated",
        ]
    )
    for application in query.all():
        profile = application.student
        writer.writerow(
            [
                application.id,
                profile.user.full_name,
                profile.user.email,
                profile.usn or "",
                profile.branch or "",
                float(profile.cgpa) if profile.cgpa is not None else "",
                application.drive.company.name,
                application.drive.job_role,
                float(application.drive.package_lpa)
                if application.drive.package_lpa is not None
                else "",
                application.status.value,
                application.applied_at.strftime("%Y-%m-%d %H:%M"),
                application.status_updated_at.strftime("%Y-%m-%d %H:%M"),
            ]
        )
    response = Response("\ufeff" + output.getvalue(), mimetype="text/csv")
    response.headers["Content-Disposition"] = (
        f"attachment; filename=applications-{date.today().isoformat()}.csv"
    )
    return response


@bp.route("/applications/<int:application_id>", methods=["GET", "POST"])
@staff_required
def application_detail(application_id):
    application = db.get_or_404(Application, application_id)
    form = ApplicationStatusForm()
    if form.validate_on_submit():
        new_status = ApplicationStatus(form.status.data)
        remarks = (form.remarks.data or "").strip() or None
        status_changed = new_status != application.status
        if not status_changed and not remarks:
            flash("No status change or remark was provided.", "info")
        else:
            application.status = new_status
            application.updated_by_id = current_user.id
            db.session.add(
                ApplicationStatusHistory(
                    application_id=application.id,
                    status=new_status,
                    remarks=remarks,
                    changed_by_id=current_user.id,
                )
            )
            if status_changed:
                notify_application_status(application, remarks)
            db.session.commit()
            flash("Application status updated.", "success")
        return redirect(url_for("manage.application_detail", application_id=application.id))
    elif request.method == "GET":
        form.status.data = application.status.value
    return render_template(
        "manage/application_detail.html",
        application=application,
        form=form,
        statuses=APPLICATION_STATUS_ORDER,
    )


# ---------------------------------------------------------------------------
# Aptitude questions and tests
# ---------------------------------------------------------------------------
@bp.get("/questions/aptitude")
@staff_required
def questions():
    search = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip()
    active = request.args.get("active", "")
    page = request.args.get("page", 1, type=int)
    query = AptitudeQuestion.query
    if search:
        query = query.filter(AptitudeQuestion.question_text.ilike(f"%{search}%"))
    if category:
        query = query.filter(AptitudeQuestion.category == category)
    if active in {"0", "1"}:
        query = query.filter(AptitudeQuestion.is_active.is_(active == "1"))
    pagination = query.order_by(AptitudeQuestion.id.desc()).paginate(
        page=page, per_page=current_app.config["ITEMS_PER_PAGE"], error_out=False
    )
    from app.constants import APTITUDE_CATEGORIES

    return render_template(
        "manage/questions.html",
        pagination=pagination,
        questions=pagination.items,
        search=search,
        category=category,
        active=active,
        categories=APTITUDE_CATEGORIES,
    )


@bp.route("/questions/aptitude/new", methods=["GET", "POST"])
@staff_required
def question_new():
    form = AptitudeQuestionForm()
    if form.validate_on_submit():
        question = AptitudeQuestion(
            category=form.category.data,
            question_text=form.question_text.data.strip(),
            option_a=form.option_a.data.strip(),
            option_b=form.option_b.data.strip(),
            option_c=form.option_c.data.strip(),
            option_d=form.option_d.data.strip(),
            correct_option=form.correct_option.data,
            difficulty=form.difficulty.data,
            explanation=(form.explanation.data or "").strip() or None,
            is_active=form.is_active.data,
            created_by_id=current_user.id,
        )
        db.session.add(question)
        db.session.commit()
        flash("Aptitude question added.", "success")
        return redirect(url_for("manage.questions"))
    return render_template("manage/question_form.html", form=form, question=None)


@bp.route("/questions/aptitude/<int:question_id>/edit", methods=["GET", "POST"])
@staff_required
def question_edit(question_id):
    question = db.get_or_404(AptitudeQuestion, question_id)
    form = AptitudeQuestionForm()
    if form.validate_on_submit():
        question.category = form.category.data
        question.question_text = form.question_text.data.strip()
        question.option_a = form.option_a.data.strip()
        question.option_b = form.option_b.data.strip()
        question.option_c = form.option_c.data.strip()
        question.option_d = form.option_d.data.strip()
        question.correct_option = form.correct_option.data
        question.difficulty = form.difficulty.data
        question.explanation = (form.explanation.data or "").strip() or None
        question.is_active = form.is_active.data
        db.session.commit()
        flash("Aptitude question updated.", "success")
        return redirect(url_for("manage.questions"))
    elif request.method == "GET":
        form.category.data = question.category
        form.question_text.data = question.question_text
        form.option_a.data = question.option_a
        form.option_b.data = question.option_b
        form.option_c.data = question.option_c
        form.option_d.data = question.option_d
        form.correct_option.data = question.correct_option
        form.difficulty.data = question.difficulty
        form.explanation.data = question.explanation
        form.is_active.data = question.is_active
    used_in_tests = TestQuestion.query.filter_by(question_id=question.id).count()
    answered = StudentAnswer.query.filter_by(question_id=question.id).count()
    return render_template(
        "manage/question_form.html",
        form=form,
        question=question,
        used_in_tests=used_in_tests,
        answered=answered,
    )


@bp.post("/questions/aptitude/<int:question_id>/delete")
@staff_required
def question_delete(question_id):
    question = db.get_or_404(AptitudeQuestion, question_id)
    if TestQuestion.query.filter_by(question_id=question.id).first():
        flash(
            "This question is used in a test and cannot be deleted. Mark it inactive instead.",
            "warning",
        )
        return redirect(url_for("manage.questions"))
    if StudentAnswer.query.filter_by(question_id=question.id).first():
        flash(
            "This question has answer history and cannot be deleted. Mark it inactive instead.",
            "warning",
        )
        return redirect(url_for("manage.questions"))
    db.session.delete(question)
    db.session.commit()
    flash("Aptitude question deleted.", "success")
    return redirect(url_for("manage.questions"))


@bp.get("/questions/tests")
@staff_required
def tests():
    test_rows = Test.query.order_by(Test.created_at.desc()).all()
    return render_template("manage/tests.html", tests=test_rows)


def _test_form_choices(form: TestForm):
    active_questions = (
        AptitudeQuestion.query.filter_by(is_active=True)
        .order_by(AptitudeQuestion.category, AptitudeQuestion.id)
        .all()
    )
    form.question_ids.choices = [
        (
            question.id,
            f"[{question.category}] {question.question_text[:90]}"
            + ("…" if len(question.question_text) > 90 else ""),
        )
        for question in active_questions
    ]
    return active_questions


@bp.route("/questions/tests/new", methods=["GET", "POST"])
@staff_required
def test_new():
    form = TestForm()
    active_questions = _test_form_choices(form)
    if form.validate_on_submit():
        test = Test(
            title=form.title.data.strip(),
            category=form.category.data,
            duration_minutes=form.duration_minutes.data,
            description=(form.description.data or "").strip() or None,
            is_active=form.is_active.data,
            created_by_id=current_user.id,
        )
        db.session.add(test)
        db.session.flush()
        for question_id in dict.fromkeys(form.question_ids.data):
            db.session.add(TestQuestion(test_id=test.id, question_id=question_id))
        db.session.commit()
        if test.is_active:
            notify_new_test(test)
            db.session.commit()
        flash("Aptitude test created.", "success")
        return redirect(url_for("manage.tests"))
    return render_template(
        "manage/test_form.html", form=form, test=None, questions=active_questions
    )


@bp.route("/questions/tests/<int:test_id>/edit", methods=["GET", "POST"])
@staff_required
def test_edit(test_id):
    test = db.get_or_404(Test, test_id)
    if test.attempts:
        flash(
            "This test already has attempts and is locked to preserve result history. "
            "Deactivate it and create a new test instead.",
            "warning",
        )
        return redirect(url_for("manage.tests"))

    form = TestForm()
    active_questions = _test_form_choices(form)
    if form.validate_on_submit():
        test.title = form.title.data.strip()
        test.category = form.category.data
        test.duration_minutes = form.duration_minutes.data
        test.description = (form.description.data or "").strip() or None
        test.is_active = form.is_active.data
        test.questions.clear()
        db.session.flush()
        for question_id in dict.fromkeys(form.question_ids.data):
            test.questions.append(TestQuestion(question_id=question_id))
        db.session.commit()
        flash("Aptitude test updated.", "success")
        return redirect(url_for("manage.tests"))
    elif request.method == "GET":
        form.title.data = test.title
        form.category.data = test.category
        form.duration_minutes.data = test.duration_minutes
        form.description.data = test.description
        form.is_active.data = test.is_active
        form.question_ids.data = [tq.question_id for tq in test.questions]
    return render_template(
        "manage/test_form.html", form=form, test=test, questions=active_questions
    )


@bp.post("/questions/tests/<int:test_id>/delete")
@staff_required
def test_delete(test_id):
    test = db.get_or_404(Test, test_id)
    if test.attempts:
        flash(
            "This test has attempts and cannot be deleted. Deactivate it instead.",
            "warning",
        )
        return redirect(url_for("manage.tests"))
    db.session.delete(test)
    db.session.commit()
    flash("Aptitude test deleted.", "success")
    return redirect(url_for("manage.tests"))


# ---------------------------------------------------------------------------
# Coding questions
# ---------------------------------------------------------------------------
@bp.get("/questions/coding")
@staff_required
def coding_questions():
    search = request.args.get("q", "").strip()
    difficulty = request.args.get("difficulty", "").strip()
    topic = request.args.get("topic", "").strip()
    page = request.args.get("page", 1, type=int)
    query = CodingQuestion.query
    if search:
        query = query.filter(CodingQuestion.title.ilike(f"%{search}%"))
    if difficulty:
        query = query.filter(CodingQuestion.difficulty == difficulty)
    if topic:
        query = query.filter(CodingQuestion.topic == topic)
    pagination = query.order_by(CodingQuestion.id.desc()).paginate(
        page=page, per_page=current_app.config["ITEMS_PER_PAGE"], error_out=False
    )
    return render_template(
        "manage/coding_questions.html",
        pagination=pagination,
        questions=pagination.items,
        search=search,
        difficulty=difficulty,
        topic=topic,
        difficulties=DIFFICULTIES,
        topics=CODING_TOPICS,
    )


@bp.route("/questions/coding/new", methods=["GET", "POST"])
@staff_required
def coding_question_new():
    form = CodingQuestionForm()
    if form.validate_on_submit():
        question = CodingQuestion(
            title=form.title.data.strip(),
            description=form.description.data.strip(),
            input_format=(form.input_format.data or "").strip() or None,
            output_format=(form.output_format.data or "").strip() or None,
            sample_input=(form.sample_input.data or "").strip() or None,
            sample_output=(form.sample_output.data or "").strip() or None,
            difficulty=form.difficulty.data,
            topic=form.topic.data,
            practice_url=(form.practice_url.data or "").strip() or None,
            is_active=form.is_active.data,
            created_by_id=current_user.id,
        )
        db.session.add(question)
        db.session.commit()
        if question.is_active:
            notify_new_coding_question(question)
            db.session.commit()
        flash("Coding question added.", "success")
        return redirect(url_for("manage.coding_questions"))
    return render_template("manage/coding_question_form.html", form=form, question=None)


@bp.route("/questions/coding/<int:question_id>/edit", methods=["GET", "POST"])
@staff_required
def coding_question_edit(question_id):
    question = db.get_or_404(CodingQuestion, question_id)
    form = CodingQuestionForm()
    if form.validate_on_submit():
        question.title = form.title.data.strip()
        question.description = form.description.data.strip()
        question.input_format = (form.input_format.data or "").strip() or None
        question.output_format = (form.output_format.data or "").strip() or None
        question.sample_input = (form.sample_input.data or "").strip() or None
        question.sample_output = (form.sample_output.data or "").strip() or None
        question.difficulty = form.difficulty.data
        question.topic = form.topic.data
        question.practice_url = (form.practice_url.data or "").strip() or None
        question.is_active = form.is_active.data
        db.session.commit()
        flash("Coding question updated.", "success")
        return redirect(url_for("manage.coding_questions"))
    elif request.method == "GET":
        form.title.data = question.title
        form.description.data = question.description
        form.input_format.data = question.input_format
        form.output_format.data = question.output_format
        form.sample_input.data = question.sample_input
        form.sample_output.data = question.sample_output
        form.difficulty.data = question.difficulty
        form.topic.data = question.topic
        form.practice_url.data = question.practice_url
        form.is_active.data = question.is_active
    bookmark_count = BookmarkedQuestion.query.filter_by(
        coding_question_id=question.id
    ).count()
    completion_count = CompletedCodingQuestion.query.filter_by(
        coding_question_id=question.id
    ).count()
    return render_template(
        "manage/coding_question_form.html",
        form=form,
        question=question,
        bookmark_count=bookmark_count,
        completion_count=completion_count,
    )


@bp.post("/questions/coding/<int:question_id>/delete")
@staff_required
def coding_question_delete(question_id):
    question = db.get_or_404(CodingQuestion, question_id)
    if BookmarkedQuestion.query.filter_by(coding_question_id=question.id).first() or (
        CompletedCodingQuestion.query.filter_by(coding_question_id=question.id).first()
    ):
        flash(
            "This question has student bookmarks/completions and cannot be deleted. "
            "Mark it inactive instead.",
            "warning",
        )
        return redirect(url_for("manage.coding_questions"))
    db.session.delete(question)
    db.session.commit()
    flash("Coding question deleted.", "success")
    return redirect(url_for("manage.coding_questions"))


# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------
@bp.route("/notifications", methods=["GET", "POST"])
@staff_required
def notifications():
    form = NotificationForm()
    if current_user.role == Role.ADMIN:
        form.audience.choices = [
            ("students", "All active students"),
            ("tpos", "All TPOs"),
            ("admins", "All admins"),
            ("all", "Everyone"),
        ]
    else:
        form.audience.choices = [("students", "All active students")]

    if form.validate_on_submit():
        audience = form.audience.data
        if current_user.role != Role.ADMIN:
            audience = "students"
        query = User.query.filter_by(is_active=True)
        if audience == "students":
            query = query.filter(User.role == Role.STUDENT)
        elif audience == "tpos":
            query = query.filter(User.role == Role.TPO)
        elif audience == "admins":
            query = query.filter(User.role == Role.ADMIN)
        recipients = query.all()
        notify_users(
            recipients,
            form.title.data.strip(),
            form.message.data.strip(),
            form.category.data,
            (form.link.data or "").strip() or None,
        )
        db.session.commit()
        flash(f"Notification sent to {len(recipients)} user(s).", "success")
        return redirect(url_for("manage.notifications"))

    recent = (
        Notification.query.order_by(Notification.created_at.desc()).limit(100).all()
    )
    category_counts = dict(
        db.session.query(Notification.category, func.count(Notification.id))
        .group_by(Notification.category)
        .all()
    )
    return render_template(
        "manage/notifications.html",
        form=form,
        notifications=recent,
        category_counts=category_counts,
    )


@bp.post("/notifications/mark-read")
@staff_required
def notifications_mark_read():
    count = mark_all_read(current_user.id)
    flash(
        f"{count} notification{'s' if count != 1 else ''} marked as read.",
        "success",
    )
    return redirect(url_for("manage.notifications"))


@bp.post("/notifications/<int:notification_id>/delete")
@staff_required
def notification_delete(notification_id):
    if current_user.role != Role.ADMIN:
        abort(403)
    notification = db.get_or_404(Notification, notification_id)
    db.session.delete(notification)
    db.session.commit()
    flash("Notification deleted for that recipient.", "success")
    return redirect(url_for("manage.notifications"))


@bp.post("/notifications/deadline-reminders")
@staff_required
def deadline_reminders():
    count = send_deadline_reminders(days=3)
    flash(
        f"Deadline reminders created for {count} eligible student/drive combination(s).",
        "success",
    )
    return redirect(url_for("manage.notifications"))
