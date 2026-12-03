"""Aptitude test lifecycle and server-side scoring."""
from datetime import datetime, timedelta, timezone

from flask import current_app

from app.extensions import db
from app.models import StudentAnswer, StudentProfile, Test, TestAttempt, TestQuestion
from app.models.base import utcnow
from app.models.test import (
    ATTEMPT_COMPLETED,
    ATTEMPT_EXPIRED,
    ATTEMPT_IN_PROGRESS,
)

VALID_OPTIONS = {"A", "B", "C", "D"}


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def expire_stale_attempts(student_id: int) -> int:
    """Finalise attempts whose timer ran out while the student was away."""
    stale = TestAttempt.query.filter(
        TestAttempt.student_id == student_id,
        TestAttempt.status == ATTEMPT_IN_PROGRESS,
        TestAttempt.expires_at < _now(),
    ).all()
    for attempt in stale:
        finalize_attempt(attempt, {}, forced_status=ATTEMPT_EXPIRED)
    return len(stale)


def start_or_resume_attempt(test: Test, student: StudentProfile) -> tuple[TestAttempt, bool]:
    """Return an open attempt, or create a new one. Second value = created."""
    now = _now()
    open_attempts = (
        TestAttempt.query.filter_by(
            test_id=test.id, student_id=student.id, status=ATTEMPT_IN_PROGRESS
        )
        .order_by(TestAttempt.started_at.desc())
        .all()
    )
    for attempt in open_attempts:
        if attempt.expires_at > now:
            return attempt, False
        finalize_attempt(attempt, {}, forced_status=ATTEMPT_EXPIRED)

    attempt = TestAttempt(
        test_id=test.id,
        student_id=student.id,
        started_at=now,
        expires_at=now + timedelta(minutes=test.duration_minutes),
        total_questions=len(test.questions),
        status=ATTEMPT_IN_PROGRESS,
    )
    db.session.add(attempt)
    db.session.commit()
    return attempt, True


def finalize_attempt(
    attempt: TestAttempt,
    selected_answers: dict,
    forced_status: str | None = None,
) -> TestAttempt:
    """Evaluate every question against server-side correct answers.

    ``selected_answers`` maps question id (int or str) to an option letter.
    Answers are never trusted as "correct"; only the selected letter is read.
    """
    if attempt.status in {ATTEMPT_COMPLETED, ATTEMPT_EXPIRED}:
        return attempt

    normalized = {str(key): str(value).upper() for key, value in selected_answers.items()}
    now = _now()
    grace = current_app.config.get("APTITUDE_GRACE_SECONDS", 45)
    overtime = now > attempt.expires_at + timedelta(seconds=grace)

    if forced_status == ATTEMPT_EXPIRED or (overtime and forced_status is None):
        final_status = ATTEMPT_EXPIRED
    else:
        final_status = ATTEMPT_COMPLETED

    test_questions = (
        TestQuestion.query.filter_by(test_id=attempt.test_id)
        .order_by(TestQuestion.id)
        .all()
    )
    score = 0
    for test_question in test_questions:
        question = test_question.question
        selected = normalized.get(str(question.id))
        if selected not in VALID_OPTIONS:
            selected = None
        is_correct = selected is not None and selected == question.correct_option
        if is_correct:
            score += 1
        db.session.add(
            StudentAnswer(
                attempt_id=attempt.id,
                question_id=question.id,
                selected_option=selected,
                is_correct=is_correct,
            )
        )

    total = len(test_questions)
    attempt.score = score
    attempt.total_questions = total
    attempt.percentage = round(score * 100 / total, 2) if total else 0
    attempt.submitted_at = now
    attempt.status = final_status
    db.session.commit()
    return attempt


def attempt_review(attempt: TestAttempt) -> list[dict]:
    """Build review data; only call after the attempt is completed."""
    answers = {answer.question_id: answer for answer in attempt.answers}
    review = []
    for test_question in attempt.test.questions:
        question = test_question.question
        answer = answers.get(question.id)
        review.append(
            {
                "question": question,
                "selected": answer.selected_option if answer else None,
                "is_correct": bool(answer and answer.is_correct),
                "correct_option": question.correct_option,
                "correct_text": question.correct_answer_text,
                "explanation": question.explanation,
            }
        )
    return review
