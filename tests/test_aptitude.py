"""Timed aptitude test lifecycle, secrecy and server-side scoring tests."""
from datetime import datetime, timedelta, timezone

from app.extensions import db
from app.models import StudentAnswer, Test, TestAttempt
from app.models.test import ATTEMPT_COMPLETED, ATTEMPT_EXPIRED, ATTEMPT_IN_PROGRESS


def _start_test(client, test_id):
    response = client.post(f"/aptitude/tests/{test_id}/start")
    assert response.status_code == 302
    return int(response.headers["Location"].rstrip("/").split("/")[-1]), response


def test_start_creates_attempt_and_never_exposes_answers(student_client, seed):
    test = seed.quantitative_test
    attempt_id, response = _start_test(student_client, test.id)
    attempt = db.session.get(TestAttempt, attempt_id)
    assert attempt.status == ATTEMPT_IN_PROGRESS
    assert attempt.student_id == seed.student.id
    assert attempt.total_questions == 1

    page = student_client.get(f"/aptitude/attempt/{attempt.id}")
    assert page.status_code == 200
    assert test.questions[0].question.question_text.encode() in page.data
    assert b"SECRET-EXPLANATION" not in page.data
    assert b"correct_option" not in page.data
    assert b"is_correct" not in page.data


def test_submit_scores_answers_on_the_server(student_client, seed):
    attempt_id, _ = _start_test(student_client, seed.quantitative_test.id)
    question_id = seed.quantitative_question.id
    response = student_client.post(
        f"/aptitude/attempt/{attempt_id}/submit",
        data={f"question_{question_id}": "A"},
        follow_redirects=False,
    )
    assert response.status_code == 302
    assert response.headers["Location"].endswith(f"/aptitude/result/{attempt_id}")

    attempt = db.session.get(TestAttempt, attempt_id)
    assert attempt.status == ATTEMPT_COMPLETED
    assert attempt.score == 1
    assert float(attempt.percentage) == 100.0
    answer = StudentAnswer.query.filter_by(attempt_id=attempt_id).one()
    assert answer.selected_option == "A"
    assert answer.is_correct is True

    result = student_client.get(f"/aptitude/result/{attempt_id}")
    assert result.status_code == 200
    assert b"SECRET-EXPLANATION" in result.data


def test_wrong_and_invalid_options_are_scored_zero(student_client, seed):
    for selected in ("B", "Z"):
        attempt_id, _ = _start_test(student_client, seed.quantitative_test.id)
        student_client.post(
            f"/aptitude/attempt/{attempt_id}/submit",
            data={f"question_{seed.quantitative_question.id}": selected},
        )
        attempt = db.session.get(TestAttempt, attempt_id)
        assert attempt.score == 0
        assert float(attempt.percentage) == 0.0
        answer = StudentAnswer.query.filter_by(attempt_id=attempt_id).one()
        assert answer.selected_option == (selected if selected in {"A", "B", "C", "D"} else None)
        assert answer.is_correct is False


def test_duplicate_submit_is_idempotent(student_client, seed):
    attempt_id, _ = _start_test(student_client, seed.quantitative_test.id)
    for _ in range(2):
        student_client.post(
            f"/aptitude/attempt/{attempt_id}/submit",
            data={f"question_{seed.quantitative_question.id}": "A"},
        )
    assert StudentAnswer.query.filter_by(attempt_id=attempt_id).count() == 1
    attempt = db.session.get(TestAttempt, attempt_id)
    assert attempt.score == 1


def test_open_attempt_is_resumed_instead_of_duplicated(student_client, seed):
    first_id, _ = _start_test(student_client, seed.quantitative_test.id)
    second_id, response = _start_test(student_client, seed.quantitative_test.id)
    assert first_id == second_id
    assert TestAttempt.query.filter_by(
        test_id=seed.quantitative_test.id, student_id=seed.student.id
    ).count() == 1
    follow = student_client.get(response.headers["Location"], follow_redirects=True)
    assert b"resumed" in follow.data


def test_expired_attempt_is_auto_finalized(student_client, seed):
    attempt_id, _ = _start_test(student_client, seed.quantitative_test.id)
    attempt = db.session.get(TestAttempt, attempt_id)
    attempt.expires_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(
        minutes=2
    )
    db.session.commit()

    response = student_client.get(
        f"/aptitude/attempt/{attempt_id}", follow_redirects=False
    )
    assert response.status_code == 302
    assert response.headers["Location"].endswith(f"/aptitude/result/{attempt_id}")

    db.session.refresh(attempt)
    assert attempt.status == ATTEMPT_EXPIRED
    assert attempt.score == 0
    assert attempt.submitted_at is not None
    assert StudentAnswer.query.filter_by(attempt_id=attempt_id).count() == 1


def test_attempt_history_and_staff_result_access(
    app, student_client, other_student_client, tpo_client, seed
):
    attempt_id, _ = _start_test(student_client, seed.quantitative_test.id)
    student_client.post(
        f"/aptitude/attempt/{attempt_id}/submit",
        data={f"question_{seed.quantitative_question.id}": "A"},
    )

    history = student_client.get("/aptitude/history")
    assert history.status_code == 200
    assert seed.quantitative_test.title.encode() in history.data

    assert (
        tpo_client.get(f"/aptitude/result/{attempt_id}?portal=staff").status_code
        == 200
    )
    assert (
        other_student_client.get(f"/aptitude/result/{attempt_id}").status_code == 403
    )
    anonymous = app.test_client().get(f"/aptitude/result/{attempt_id}")
    assert anonymous.status_code == 302


def test_attempt_without_questions_is_not_started(student_client, seed):
    empty_test = Test(
        title="Empty Test",
        category="Verbal Ability",
        duration_minutes=10,
        is_active=True,
        created_by_id=seed.tpo.id,
    )
    db.session.add(empty_test)
    db.session.commit()

    response = student_client.post(
        f"/aptitude/tests/{empty_test.id}/start", follow_redirects=True
    )
    assert response.status_code == 200
    assert b"no questions" in response.data
    assert TestAttempt.query.filter_by(test_id=empty_test.id).count() == 0


def test_staff_only_sees_results_for_completed_attempts(tpo_client, seed, app):
    attempt = TestAttempt(
        test_id=seed.quantitative_test.id,
        student_id=seed.student.id,
        expires_at=datetime.now(timezone.utc).replace(tzinfo=None)
        + timedelta(minutes=15),
        status="In Progress",
        total_questions=1,
    )
    db.session.add(attempt)
    db.session.commit()
    response = tpo_client.get(f"/aptitude/result/{attempt.id}?portal=staff")
    assert response.status_code == 403
