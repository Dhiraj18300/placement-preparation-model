"""Aptitude practice: timed tests, server-side evaluation and review."""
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
from sqlalchemy import func

from app.aptitude import bp
from app.constants import APTITUDE_CATEGORIES, Role
from app.decorators import student_required
from app.extensions import db
from app.models import StudentProfile, Test, TestAttempt, TestQuestion
from app.models.test import ATTEMPT_COMPLETED, ATTEMPT_EXPIRED
from app.services.aptitude import (
    attempt_review,
    expire_stale_attempts,
    finalize_attempt,
    start_or_resume_attempt,
)
from app.services.readiness import category_performance, test_statistics


def _profile() -> StudentProfile:
    profile = current_user.profile
    if profile is None:
        profile = StudentProfile(user_id=current_user.id)
        db.session.add(profile)
        db.session.commit()
    return profile


def _attempt_for_current_user(attempt_id: int) -> TestAttempt:
    attempt = db.session.get(TestAttempt, attempt_id)
    if not attempt:
        abort(404)
    is_owner = current_user.role == Role.STUDENT and attempt.student.user_id == current_user.id
    is_staff = current_user.role in {Role.TPO, Role.ADMIN}
    if not (is_owner or is_staff):
        abort(403)
    return attempt


@bp.get("/")
@student_required
def index():
    profile = _profile()
    expire_stale_attempts(profile.id)

    tests = (
        Test.query.filter_by(is_active=True)
        .order_by(Test.category.asc(), Test.duration_minutes.asc())
        .all()
    )
    tests = [test for test in tests if test.question_count > 0]
    grouped = {category: [] for category in APTITUDE_CATEGORIES}
    for test in tests:
        grouped.setdefault(test.category, []).append(test)

    recent_attempts = (
        TestAttempt.query.filter(
            TestAttempt.student_id == profile.id,
            TestAttempt.status.in_([ATTEMPT_COMPLETED, ATTEMPT_EXPIRED]),
        )
        .order_by(TestAttempt.submitted_at.desc())
        .limit(6)
        .all()
    )
    stats = test_statistics(profile)
    performance = category_performance(profile)
    return render_template(
        "aptitude/index.html",
        grouped_tests=grouped,
        recent_attempts=recent_attempts,
        stats=stats,
        performance=performance,
        profile=profile,
    )


@bp.post("/tests/<int:test_id>/start")
@student_required
def start_test(test_id):
    profile = _profile()
    test = Test.query.filter_by(id=test_id, is_active=True).first_or_404()
    if test.question_count == 0:
        flash("This test has no questions yet. Please try another test.", "warning")
        return redirect(url_for("aptitude.index"))
    attempt, created = start_or_resume_attempt(test, profile)
    if not created:
        flash("You resumed your in-progress attempt.", "info")
    return redirect(url_for("aptitude.take_test", attempt_id=attempt.id))


@bp.get("/attempt/<int:attempt_id>")
@student_required
def take_test(attempt_id):
    attempt = TestAttempt.query.filter_by(
        id=attempt_id, student_id=_profile().id
    ).first_or_404()
    if attempt.is_completed:
        return redirect(url_for("aptitude.result", attempt_id=attempt.id))
    if attempt.remaining_seconds <= 0:
        finalize_attempt(attempt, {}, forced_status=ATTEMPT_EXPIRED)
        flash("Time expired. Your test was submitted automatically.", "warning")
        return redirect(url_for("aptitude.result", attempt_id=attempt.id))

    # Only the data needed to render the test is sent to the template. Correct
    # answers and explanations stay on the server until submission.
    questions = []
    for test_question in attempt.test.questions:
        question = test_question.question
        questions.append(
            {
                "id": question.id,
                "text": question.question_text,
                "options": question.options,
            }
        )
    return render_template(
        "aptitude/test.html",
        attempt=attempt,
        questions=questions,
        remaining_seconds=attempt.remaining_seconds,
    )


@bp.post("/attempt/<int:attempt_id>/submit")
@student_required
def submit_test(attempt_id):
    attempt = TestAttempt.query.filter_by(
        id=attempt_id, student_id=_profile().id
    ).first_or_404()
    if attempt.is_completed:
        return redirect(url_for("aptitude.result", attempt_id=attempt.id))

    answers = {}
    for test_question in attempt.test.questions:
        field = f"question_{test_question.question_id}"
        value = request.form.get(field)
        if value:
            answers[test_question.question_id] = value

    finalize_attempt(attempt, answers)
    if attempt.status == ATTEMPT_EXPIRED:
        flash("Your test was submitted after the timer expired.", "warning")
    else:
        flash("Test submitted and evaluated successfully.", "success")
    return redirect(url_for("aptitude.result", attempt_id=attempt.id))


@bp.get("/result/<int:attempt_id>")
@login_required
def result(attempt_id):
    attempt = _attempt_for_current_user(attempt_id)
    if not attempt.is_completed:
        if current_user.role == Role.STUDENT and attempt.student.user_id == current_user.id:
            return redirect(url_for("aptitude.take_test", attempt_id=attempt.id))
        abort(403)
    review = attempt_review(attempt)
    return render_template(
        "aptitude/result.html",
        attempt=attempt,
        review=review,
        is_staff=current_user.role in {Role.TPO, Role.ADMIN},
    )


@bp.get("/history")
@student_required
def history():
    profile = _profile()
    expire_stale_attempts(profile.id)
    page = request.args.get("page", 1, type=int)
    pagination = (
        TestAttempt.query.filter_by(student_id=profile.id)
        .order_by(TestAttempt.started_at.desc())
        .paginate(
            page=page,
            per_page=current_app.config["ITEMS_PER_PAGE"],
            error_out=False,
        )
    )
    stats = test_statistics(profile)
    return render_template(
        "aptitude/history.html",
        pagination=pagination,
        attempts=pagination.items,
        stats=stats,
    )
