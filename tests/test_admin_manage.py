"""Staff/admin CRUD, business safeguards and statistics tests."""
from datetime import date, datetime, timedelta, timezone

from app.constants import ApplicationStatus, DriveStatus, Role
from app.extensions import db
from app.models import (
    Application,
    AptitudeQuestion,
    CodingQuestion,
    Company,
    PlacementDrive,
    Test,
    TestAttempt,
    User,
)
from app.models.test import ATTEMPT_COMPLETED
from tests.conftest import login

NOW = datetime.now(timezone.utc).replace(tzinfo=None)


def _apply(student_client, seed):
    response = student_client.post(f"/placements/{seed.open_drive.id}/apply")
    assert response.status_code == 302
    return Application.query.filter_by(
        drive_id=seed.open_drive.id, student_id=seed.student.id
    ).one()


def test_company_with_drives_cannot_be_deleted(tpo_client, seed):
    response = tpo_client.post(
        f"/manage/companies/{seed.company.id}/delete", follow_redirects=True
    )
    assert response.status_code == 200
    assert b"cannot be deleted" in response.data
    assert db.session.get(Company, seed.company.id) is not None


def test_drive_with_applications_cannot_be_deleted(student_client, tpo_client, seed):
    _apply(student_client, seed)
    response = tpo_client.post(
        f"/manage/drives/{seed.open_drive.id}/delete", follow_redirects=True
    )
    assert response.status_code == 200
    assert b"cannot be deleted" in response.data
    assert db.session.get(PlacementDrive, seed.open_drive.id) is not None


def test_test_with_attempts_is_locked(tpo_client, seed):
    db.session.add(
        TestAttempt(
            test_id=seed.quantitative_test.id,
            student_id=seed.student.id,
            started_at=NOW,
            expires_at=NOW + timedelta(minutes=15),
            status="In Progress",
            total_questions=1,
        )
    )
    db.session.commit()

    delete = tpo_client.post(
        f"/manage/questions/tests/{seed.quantitative_test.id}/delete",
        follow_redirects=True,
    )
    assert b"cannot be deleted" in delete.data
    assert db.session.get(Test, seed.quantitative_test.id) is not None

    edit = tpo_client.get(f"/manage/questions/tests/{seed.quantitative_test.id}/edit")
    assert edit.status_code == 302
    assert db.session.get(Test, seed.quantitative_test.id) is not None


def test_question_used_in_test_cannot_be_deleted(tpo_client, seed):
    response = tpo_client.post(
        f"/manage/questions/aptitude/{seed.quantitative_question.id}/delete",
        follow_redirects=True,
    )
    assert b"cannot be deleted" in response.data


def test_coding_question_with_student_activity_cannot_be_deleted(
    student_client, tpo_client, seed
):
    question = seed.coding_questions[0]
    student_client.post(f"/coding/{question.id}/complete")
    response = tpo_client.post(
        f"/manage/questions/coding/{question.id}/delete", follow_redirects=True
    )
    assert b"cannot be deleted" in response.data
    assert db.session.get(CodingQuestion, question.id) is not None


def test_unused_company_drive_question_and_coding_question_can_be_deleted(
    tpo_client, seed
):
    company = Company(name="Temporary Co")
    db.session.add(company)
    db.session.flush()
    drive = PlacementDrive(
        company=company,
        job_role="Temporary Role",
        status=DriveStatus.DRAFT,
        application_open_date=date.today(),
        application_deadline=date.today() + timedelta(days=20),
        created_by_id=seed.tpo.id,
    )
    question = AptitudeQuestion(
        category="Verbal Ability",
        question_text="Which word is a synonym of brief?",
        option_a="Short",
        option_b="Long",
        option_c="Loud",
        option_d="Late",
        correct_option="A",
        difficulty="Easy",
    )
    coding = CodingQuestion(
        title="Delete Me",
        description="A disposable coding problem.",
        difficulty="Easy",
        topic="Arrays",
    )
    db.session.add_all([drive, question, coding])
    db.session.commit()
    drive_id, company_id, coding_id = drive.id, company.id, coding.id
    question_id = question.id

    assert tpo_client.post(f"/manage/drives/{drive_id}/delete").status_code == 302
    assert db.session.get(PlacementDrive, drive_id) is None
    assert tpo_client.post(f"/manage/companies/{company_id}/delete").status_code == 302
    assert db.session.get(Company, company_id) is None

    # This question is not used by any test and has no answer history.
    assert tpo_client.post(
        f"/manage/questions/aptitude/{question_id}/delete"
    ).status_code == 302
    assert tpo_client.post(
        f"/manage/questions/coding/{coding_id}/delete"
    ).status_code == 302


def test_staff_creates_and_edits_a_drive(tpo_client, seed):
    today = date.today()
    payload = {
        "company_id": str(seed.company.id),
        "job_role": "Backend Developer",
        "package_lpa": "10.5",
        "location": "Hyderabad",
        "openings": "4",
        "job_description": "Design APIs and data services.",
        "status": "Draft",
        "application_open_date": today.isoformat(),
        "application_deadline": (today + timedelta(days=30)).isoformat(),
        "branches": ["CSE", "ISE"],
        "required_skills": "Python, SQL",
        "min_cgpa": "7.5",
        "max_active_backlogs": "0",
        "max_previous_backlogs": "1",
        "min_tenth_percentage": "70",
        "min_twelfth_percentage": "70",
        "graduation_year": "2027",
    }
    response = tpo_client.post("/manage/drives/new", data=payload)
    assert response.status_code == 302
    drive = PlacementDrive.query.filter_by(job_role="Backend Developer").one()
    assert drive.status == DriveStatus.DRAFT
    assert drive.company_id == seed.company.id
    assert drive.branch_names == ["CSE", "ISE"]
    assert drive.required_skill_names == ["Python", "SQL"]
    assert drive.eligibility is not None
    assert round(float(drive.eligibility.min_cgpa), 2) == 7.5

    payload["job_role"] = "Senior Backend Developer"
    payload["location"] = "Remote"
    edit = tpo_client.post(f"/manage/drives/{drive.id}/edit", data=payload)
    assert edit.status_code == 302
    db.session.refresh(drive)
    assert drive.job_role == "Senior Backend Developer"
    assert drive.location == "Remote"


def test_drive_form_rejects_deadline_before_opening(tpo_client, seed):
    today = date.today()
    response = tpo_client.post(
        "/manage/drives/new",
        data={
            "company_id": str(seed.company.id),
            "job_role": "Invalid Dates",
            "status": "Draft",
            "application_open_date": today.isoformat(),
            "application_deadline": (today - timedelta(days=1)).isoformat(),
            "branches": ["CSE"],
        },
    )
    assert response.status_code == 200
    assert PlacementDrive.query.filter_by(job_role="Invalid Dates").count() == 0


def test_drive_publish_rejects_past_deadline(tpo_client, seed):
    seed.draft_drive.application_deadline = date.today() - timedelta(days=1)
    db.session.commit()
    response = tpo_client.post(
        f"/manage/drives/{seed.draft_drive.id}/status",
        data={"action": "publish"},
        follow_redirects=True,
    )
    assert b"deadline has already passed" in response.data
    db.session.refresh(seed.draft_drive)
    assert seed.draft_drive.status == DriveStatus.DRAFT


def test_create_test_rejects_questions_from_another_category(tpo_client, seed):
    response = tpo_client.post(
        "/manage/questions/tests/new",
        data={
            "title": "Mixed Test",
            "category": "Quantitative Aptitude",
            "duration_minutes": "15",
            "question_ids": [seed.questions["Logical Reasoning"].id],
        },
    )
    assert response.status_code == 200
    assert b"selected category" in response.data
    assert Test.query.filter_by(title="Mixed Test").count() == 0


def test_create_test_with_matching_questions(tpo_client, seed):
    response = tpo_client.post(
        "/manage/questions/tests/new",
        data={
            "title": "Quant Test Two",
            "category": "Quantitative Aptitude",
            "duration_minutes": "20",
            "description": "Second quantitative test.",
            "question_ids": [seed.quantitative_question.id],
            "is_active": "y",
        },
    )
    assert response.status_code == 302
    test = Test.query.filter_by(title="Quant Test Two").one()
    assert test.duration_minutes == 20
    assert test.question_count == 1
    # Publishing an active test sends an in-app notification to every student.
    from app.models import Notification

    assert Notification.query.filter_by(title="New aptitude test: Quant Test Two").count() == 2


def test_create_coding_question_and_notify_students(tpo_client, seed):
    response = tpo_client.post(
        "/manage/questions/coding/new",
        data={
            "title": "Binary Search",
            "description": "Implement binary search over a sorted array.",
            "input_format": "n and target",
            "output_format": "Index or -1",
            "sample_input": "5 3",
            "sample_output": "2",
            "difficulty": "Easy",
            "topic": "Searching",
            "practice_url": "https://leetcode.example/binary-search",
            "is_active": "y",
        },
    )
    assert response.status_code == 302
    question = CodingQuestion.query.filter_by(title="Binary Search").one()
    assert question.is_active is True
    from app.models import Notification

    assert Notification.query.filter_by(
        title="New coding practice: Binary Search"
    ).count() == 2


def test_csv_export_contains_application_rows(student_client, tpo_client, seed):
    application = _apply(student_client, seed)
    response = tpo_client.get("/manage/applications/export")
    assert response.status_code == 200
    assert response.mimetype == "text/csv"
    assert "attachment; filename=applications-" in response.headers["Content-Disposition"]
    text = response.data.decode("utf-8-sig")
    assert "Application ID" in text
    assert seed.student_user.full_name in text
    assert str(application.id) in text
    assert "Acme Corp" in text


def test_admin_creates_tpo_who_can_sign_in(app, admin_client, seed):
    response = admin_client.post(
        "/admin/tpos/new",
        data={
            "full_name": "New TPO",
            "email": "new.tpo@placementpro.test",
            "password": "NewTpo@123",
            "confirm_password": "NewTpo@123",
        },
        follow_redirects=False,
    )
    assert response.status_code == 302
    user = User.query.filter_by(email="new.tpo@placementpro.test").one()
    assert user.role == Role.TPO
    assert user.check_password("NewTpo@123")

    client = app.test_client()
    login_response = login(client, user.email, "NewTpo@123", portal="staff")
    assert login_response.status_code == 302
    assert login_response.headers["Location"].endswith("/tpo/dashboard")


def test_admin_deactivates_student_and_blocks_login(app, admin_client, seed):
    response = admin_client.post(f"/admin/students/{seed.other_user.id}/toggle")
    assert response.status_code == 302
    db.session.refresh(seed.other_user)
    assert seed.other_user.is_active is False

    client = app.test_client()
    login_response = login(client, seed.other_user.email, seed.passwords["student"])
    assert login_response.status_code == 200
    assert b"deactivated" in login_response.data


def test_admin_resets_student_password_and_invalidates_old_one(admin_client, seed):
    response = admin_client.post(
        f"/admin/students/{seed.student_user.id}/reset-password", follow_redirects=True
    )
    assert response.status_code == 200
    assert b"Temporary password" in response.data
    db.session.refresh(seed.student_user)
    assert seed.student_user.check_password(seed.passwords["student"]) is False


def test_admin_edits_student_account(admin_client, seed):
    response = admin_client.post(
        f"/admin/students/{seed.student_user.id}/edit",
        data={
            "full_name": "Aarav Updated",
            "email": "aarav.updated@student.test",
            "is_active": "y",
        },
        follow_redirects=False,
    )
    assert response.status_code == 302
    db.session.refresh(seed.student_user)
    assert seed.student_user.full_name == "Aarav Updated"
    assert seed.student_user.email == "aarav.updated@student.test"
    assert seed.student_user.is_active is True


def test_admin_test_results_and_statistics_pages(admin_client, seed):
    db.session.add(
        TestAttempt(
            test_id=seed.quantitative_test.id,
            student_id=seed.student.id,
            started_at=NOW - timedelta(minutes=20),
            expires_at=NOW - timedelta(minutes=5),
            submitted_at=NOW - timedelta(minutes=6),
            score=1,
            total_questions=1,
            percentage=100,
            status=ATTEMPT_COMPLETED,
        )
    )
    db.session.commit()

    results = admin_client.get("/admin/test-results")
    assert results.status_code == 200
    assert seed.quantitative_test.title.encode() in results.data
    statistics = admin_client.get("/admin/statistics")
    assert statistics.status_code == 200


def test_tpo_dashboard_and_manage_student_directory(tpo_client, seed):
    dashboard = tpo_client.get("/tpo/dashboard")
    assert dashboard.status_code == 200
    assert b"Aarav" in dashboard.data or b"Acme" in dashboard.data
    directory = tpo_client.get("/manage/students")
    assert directory.status_code == 200
    assert b"Aarav" in directory.data
    profile = tpo_client.get(f"/manage/students/{seed.student.id}")
    assert profile.status_code == 200
