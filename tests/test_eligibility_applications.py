"""Server-side eligibility rules and placement application tests."""
from datetime import date, timedelta

from app.constants import ApplicationStatus, DriveStatus
from app.extensions import db
from app.models import (
    Application,
    ApplicationStatusHistory,
    Company,
    Notification,
    PlacementDrive,
)
from app.services.eligibility import evaluate_drive, profile_ready_for_application


def test_eligible_student_passes_every_criterion(seed):
    result = evaluate_drive(seed.open_drive, seed.student)
    assert result.eligible is True
    assert result.failed_checks == []
    assert result.missing_profile_fields == []
    assert result.passed_count == len(result.checks)
    assert "satisfy all" in result.summary
    labels = {check.key for check in result.checks}
    assert {
        "cgpa",
        "branch",
        "active_backlogs",
        "previous_backlogs",
        "tenth",
        "twelfth",
        "graduation_year",
        "skills",
    } <= labels


def test_ineligible_and_missing_profile_values_explain_failures(seed):
    seed.student.cgpa = 6.0
    seed.student.tenth_percentage = None
    seed.student.branch = "ME"
    db.session.flush()

    result = evaluate_drive(seed.open_drive, seed.student)
    assert result.eligible is False
    failed = {check.key: check for check in result.failed_checks}
    assert failed["cgpa"].passed is False
    assert failed["branch"].passed is False
    assert failed["tenth"].missing is True
    assert failed["tenth"].actual == "Not provided"
    assert "10th percentage" in result.missing_profile_fields
    assert "do not satisfy" in result.summary


def test_drive_without_criteria_is_eligible(seed):
    today = date.today()
    drive = PlacementDrive(
        company=seed.company,
        job_role="General Trainee",
        status=DriveStatus.PUBLISHED,
        application_open_date=today - timedelta(days=1),
        application_deadline=today + timedelta(days=5),
        created_by_id=seed.tpo.id,
    )
    db.session.add(drive)
    db.session.commit()

    result = evaluate_drive(drive, seed.student)
    assert result.eligible is True
    assert result.checks == []


def test_profile_ready_requires_core_academic_fields(seed):
    assert profile_ready_for_application(seed.student) == (True, [])
    seed.student.tenth_percentage = None
    seed.student.graduation_year = None
    db.session.flush()
    ready, missing = profile_ready_for_application(seed.student)
    assert ready is False
    assert "10th percentage" in missing
    assert "graduation year" in missing


def test_eligibility_pages_render_pass_and_fail_details(student_client, seed):
    for drive in (seed.open_drive, seed.high_cgpa_drive):
        response = student_client.get(f"/placements/{drive.id}/eligibility")
        assert response.status_code == 200
        assert b"Minimum CGPA" in response.data

    checker = student_client.get("/placements/eligibility-checker")
    assert checker.status_code == 200
    assert b"Eligibility" in checker.data


def test_apply_creates_application_history_and_notification(student_client, seed):
    response = student_client.post(
        f"/placements/{seed.open_drive.id}/apply", follow_redirects=False
    )
    assert response.status_code == 302
    assert "/student/applications/" in response.headers["Location"]

    application = Application.query.filter_by(
        drive_id=seed.open_drive.id, student_id=seed.student.id
    ).one()
    assert application.status == ApplicationStatus.APPLIED
    history = ApplicationStatusHistory.query.filter_by(
        application_id=application.id
    ).all()
    assert len(history) == 1
    assert history[0].status == ApplicationStatus.APPLIED
    assert history[0].changed_by_id == seed.student_user.id
    assert "submitted" in history[0].remarks

    notification = Notification.query.filter_by(
        user_id=seed.student_user.id, category="Application"
    ).one()
    assert "Application submitted" in notification.title
    assert f"/student/applications/{application.id}" == notification.link

    detail = student_client.get(response.headers["Location"])
    assert detail.status_code == 200
    assert b"Applied" in detail.data


def test_duplicate_application_is_blocked(student_client, seed):
    student_client.post(f"/placements/{seed.open_drive.id}/apply")
    response = student_client.post(
        f"/placements/{seed.open_drive.id}/apply", follow_redirects=True
    )
    assert response.status_code == 200
    assert b"already applied" in response.data
    assert (
        Application.query.filter_by(
            drive_id=seed.open_drive.id, student_id=seed.student.id
        ).count()
        == 1
    )


def test_ineligible_student_is_blocked_by_server(student_client, seed):
    response = student_client.post(
        f"/placements/{seed.high_cgpa_drive.id}/apply", follow_redirects=True
    )
    assert response.status_code == 200
    assert b"not eligible" in response.data
    assert (
        Application.query.filter_by(
            drive_id=seed.high_cgpa_drive.id, student_id=seed.student.id
        ).count()
        == 0
    )


def test_application_too_early_or_expired_is_blocked(student_client, seed):
    response = student_client.post(
        f"/placements/{seed.expired_drive.id}/apply", follow_redirects=True
    )
    assert response.status_code == 200
    assert b"not currently accepting applications" in response.data
    assert (
        Application.query.filter_by(
            drive_id=seed.expired_drive.id, student_id=seed.student.id
        ).count()
        == 0
    )


def test_incomplete_profile_redirects_before_eligibility(student_client, seed):
    seed.student.twelfth_percentage = None
    db.session.commit()
    response = student_client.post(
        f"/placements/{seed.open_drive.id}/apply", follow_redirects=True
    )
    assert response.status_code == 200
    assert b"Complete these profile fields" in response.data
    assert (
        Application.query.filter_by(
            drive_id=seed.open_drive.id, student_id=seed.student.id
        ).count()
        == 0
    )


def test_draft_and_unpublished_drives_are_hidden(student_client, seed):
    response = student_client.get(f"/placements/{seed.draft_drive.id}")
    assert response.status_code == 404
    listing = student_client.get("/placements/")
    assert listing.status_code == 200
    assert b"Draft Data Role" not in listing.data


def test_application_detail_is_owned_by_student(
    student_client, other_student_client, seed
):
    student_client.post(f"/placements/{seed.open_drive.id}/apply")
    application = Application.query.filter_by(
        drive_id=seed.open_drive.id, student_id=seed.student.id
    ).one()
    assert student_client.get(f"/student/applications/{application.id}").status_code == 200
    assert (
        other_student_client.get(f"/student/applications/{application.id}").status_code
        == 404
    )


def test_staff_can_view_eligible_students_list(tpo_client, seed):
    response = tpo_client.get(
        f"/manage/drives/{seed.open_drive.id}/eligible-students"
    )
    assert response.status_code == 200
    assert b"Aarav" in response.data
    assert b"Diya" in response.data


def test_new_company_form_requires_unique_name(tpo_client, seed):
    duplicate = tpo_client.post(
        "/manage/companies/new",
        data={"name": seed.company.name, "industry": "Software"},
    )
    assert duplicate.status_code == 200
    assert b"already exists" in duplicate.data


def test_company_created_by_staff_appears_in_directory(tpo_client):
    response = tpo_client.post(
        "/manage/companies/new",
        data={
            "name": "Beta Technologies",
            "industry": "Fintech",
            "website": "https://beta.example",
            "description": "Payments platform.",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"Beta Technologies" in response.data
    assert Company.query.filter_by(name="Beta Technologies").count() == 1
