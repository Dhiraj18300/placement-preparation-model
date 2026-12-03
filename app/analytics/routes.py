"""Student placement readiness analytics page."""
from flask import Blueprint, render_template
from flask_login import current_user

from app.analytics import bp
from app.decorators import student_required
from app.extensions import db
from app.models import StudentProfile, TestAttempt
from app.models.test import ATTEMPT_COMPLETED
from app.services.readiness import (
    category_performance,
    coding_topic_progress,
    get_readiness,
    test_statistics,
)


@bp.get("/")
@student_required
def index():
    profile = current_user.profile
    if profile is None:
        profile = StudentProfile(user_id=current_user.id)
        db.session.add(profile)
        db.session.commit()

    readiness = get_readiness(profile)
    attempts = (
        TestAttempt.query.filter_by(student_id=profile.id, status=ATTEMPT_COMPLETED)
        .order_by(TestAttempt.submitted_at.desc())
        .limit(20)
        .all()
    )
    return render_template(
        "analytics/index.html",
        profile=profile,
        readiness=readiness,
        performance=category_performance(profile),
        coding_progress=coding_topic_progress(profile),
        stats=test_statistics(profile),
        recent_attempts=attempts,
    )
