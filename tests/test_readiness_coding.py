"""Readiness formula, incomplete-data handling and coding practice tests."""
from datetime import datetime, timedelta, timezone

from app.constants import APTITUDE_CATEGORIES
from app.extensions import db
from app.models import (
    BookmarkedQuestion,
    CompletedCodingQuestion,
    CodingQuestion,
    StudentAnswer,
    TestAttempt,
)
from app.models.test import ATTEMPT_COMPLETED, ATTEMPT_IN_PROGRESS
from app.services.readiness import get_readiness

NOW = datetime.now(timezone.utc).replace(tzinfo=None)


def _completed_attempt(seed, category: str, percentage: float):
    test = seed.tests[category]
    attempt = TestAttempt(
        test_id=test.id,
        student_id=seed.student.id,
        started_at=NOW - timedelta(minutes=20),
        expires_at=NOW - timedelta(minutes=5),
        submitted_at=NOW - timedelta(minutes=6),
        score=int(percentage / 10),
        total_questions=10,
        percentage=percentage,
        status=ATTEMPT_COMPLETED,
    )
    db.session.add(attempt)
    db.session.flush()
    return attempt


def _complete_coding(seed, count: int):
    for question in seed.coding_questions[:count]:
        db.session.add(
            CompletedCodingQuestion(
                user_id=seed.student_user.id,
                coding_question_id=question.id,
            )
        )
    db.session.flush()


def test_readiness_is_incomplete_without_all_four_components(seed):
    readiness = get_readiness(seed.student)
    assert readiness["complete"] is False
    assert readiness["overall"] is None
    assert set(readiness["missing_components"]) == {
        "Aptitude",
        "Logical Reasoning",
        "Technical Knowledge",
        "Coding",
    }
    assert all(component["has_data"] is False for component in readiness["components"])
    assert readiness["coding"]["total"] == 4
    assert readiness["coding"]["completed"] == 0


def test_readiness_uses_25_20_25_30_weights(seed):
    _completed_attempt(seed, "Quantitative Aptitude", 80.0)
    _completed_attempt(seed, "Logical Reasoning", 70.0)
    _completed_attempt(seed, "Technical MCQ", 90.0)
    _complete_coding(seed, 1)
    db.session.commit()

    readiness = get_readiness(seed.student)
    assert readiness["complete"] is True
    assert readiness["overall"] == 64.0
    scores = {component["key"]: component["score"] for component in readiness["components"]}
    assert scores == {"aptitude": 80.0, "logical": 70.0, "technical": 90.0, "coding": 25.0}
    weights = {
        component["key"]: component["weight"] for component in readiness["components"]
    }
    assert weights == {"aptitude": 25, "logical": 20, "technical": 25, "coding": 30}
    assert readiness["strongest"]["key"] == "technical"
    assert readiness["weakest"]["key"] == "coding"
    assert readiness["coding"]["completed"] == 1
    assert readiness["coding"]["total"] == 4
    assert len(readiness["trend"]) == 3


def test_readiness_ignores_in_progress_attempts(seed):
    test = seed.tests["Quantitative Aptitude"]
    db.session.add(
        TestAttempt(
            test_id=test.id,
            student_id=seed.student.id,
            started_at=NOW - timedelta(minutes=5),
            expires_at=NOW + timedelta(minutes=10),
            score=10,
            total_questions=10,
            percentage=99,
            status=ATTEMPT_IN_PROGRESS,
        )
    )
    db.session.commit()
    readiness = get_readiness(seed.student)
    aptitude = next(
        component for component in readiness["components"] if component["key"] == "aptitude"
    )
    assert aptitude["score"] is None
    assert readiness["overall"] is None


def test_coding_completion_is_capped_and_counts_only_active_questions(seed):
    _completed_attempt(seed, "Quantitative Aptitude", 100)
    _completed_attempt(seed, "Logical Reasoning", 100)
    _completed_attempt(seed, "Technical MCQ", 100)
    _complete_coding(seed, 4)
    db.session.commit()

    readiness = get_readiness(seed.student)
    coding = next(
        component for component in readiness["components"] if component["key"] == "coding"
    )
    assert coding["score"] == 100.0
    assert readiness["coding"]["total"] == 4
    assert readiness["coding"]["completed"] == 4
    assert readiness["overall"] == 100.0

    # An inactive question is not part of the readiness denominator.
    inactive = CodingQuestion.query.filter_by(is_active=False).one()
    assert inactive.id not in {q.id for q in seed.coding_questions}


def test_coding_bookmark_and_complete_toggle(student_client, seed):
    question = seed.coding_questions[0]

    first = student_client.post(f"/coding/{question.id}/bookmark", follow_redirects=True)
    assert first.status_code == 200
    assert b"bookmarked" in first.data
    assert BookmarkedQuestion.query.filter_by(
        user_id=seed.student_user.id, coding_question_id=question.id
    ).count() == 1

    second = student_client.post(f"/coding/{question.id}/bookmark", follow_redirects=True)
    assert b"removed" in second.data
    assert BookmarkedQuestion.query.filter_by(
        user_id=seed.student_user.id, coding_question_id=question.id
    ).count() == 0

    third = student_client.post(f"/coding/{question.id}/complete", follow_redirects=True)
    assert b"completed" in third.data
    assert CompletedCodingQuestion.query.filter_by(
        user_id=seed.student_user.id, coding_question_id=question.id
    ).count() == 1

    fourth = student_client.post(f"/coding/{question.id}/complete", follow_redirects=True)
    assert b"not completed" in fourth.data
    assert CompletedCodingQuestion.query.filter_by(
        user_id=seed.student_user.id, coding_question_id=question.id
    ).count() == 0


def test_coding_filters_and_inactive_question_visibility(student_client, seed):
    hard = CodingQuestion.query.filter_by(title="Edit Distance").one()
    student_client.post(f"/coding/{hard.id}/complete")
    completed = student_client.get("/coding/?difficulty=Hard&status=completed")
    assert completed.status_code == 200
    assert b"Edit Distance" in completed.data
    assert b"Two Sum" not in completed.data

    inactive = CodingQuestion.query.filter_by(is_active=False).one()
    assert student_client.get(f"/coding/{inactive.id}").status_code == 404


def test_coding_detail_and_analytics_pages(student_client, seed):
    question = seed.coding_questions[0]
    detail = student_client.get(f"/coding/{question.id}")
    assert detail.status_code == 200
    assert question.title.encode() in detail.data
    analytics = student_client.get("/analytics/")
    assert analytics.status_code == 200
    assert b"Readiness" in analytics.data


def test_analytics_page_shows_incomplete_message(student_client):
    response = student_client.get("/analytics/")
    assert response.status_code == 200
    assert b"incomplete" in response.data.lower() or b"not enough" in response.data.lower()
