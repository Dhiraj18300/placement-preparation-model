"""Render every main page for each role with real fixture rows."""
import pytest

from app.extensions import db


@pytest.mark.parametrize(
    "path",
    [
        "/",
        "/health",
        "/auth/login",
        "/auth/register",
    ],
)
def test_public_pages_render(client, path):
    response = client.get(path)
    assert response.status_code == 200


def test_all_student_pages_render(student_client, seed):
    paths = [
        "/student/dashboard",
        "/student/profile",
        "/student/resume",
        "/student/applications",
        "/student/notifications",
        "/placements/",
        "/placements/eligibility-checker",
        f"/placements/{seed.open_drive.id}",
        f"/placements/{seed.open_drive.id}/eligibility",
        "/aptitude/",
        "/aptitude/history",
        "/coding/",
        "/analytics/",
        f"/coding/{seed.coding_questions[0].id}",
    ]
    for path in paths:
        response = student_client.get(path)
        assert response.status_code == 200, path


def test_all_tpo_pages_render(student_client, tpo_client, seed):
    student_client.post(f"/placements/{seed.open_drive.id}/apply")
    from app.models import Application

    application = Application.query.filter_by(drive_id=seed.open_drive.id).one()

    paths = [
        "/tpo/dashboard",
        "/manage/companies",
        "/manage/companies/new",
        f"/manage/companies/{seed.company.id}/edit",
        "/manage/drives",
        "/manage/drives/new",
        f"/manage/drives/{seed.open_drive.id}/edit",
        f"/manage/drives/{seed.open_drive.id}/eligible-students",
        "/manage/students",
        f"/manage/students/{seed.student.id}",
        "/manage/applications",
        "/manage/applications/export",
        f"/manage/applications/{application.id}",
        "/manage/questions/aptitude",
        "/manage/questions/aptitude/new",
        f"/manage/questions/aptitude/{seed.quantitative_question.id}/edit",
        "/manage/questions/tests",
        "/manage/questions/tests/new",
        f"/manage/questions/tests/{seed.quantitative_test.id}/edit",
        "/manage/questions/coding",
        "/manage/questions/coding/new",
        f"/manage/questions/coding/{seed.coding_questions[0].id}/edit",
        "/manage/notifications",
    ]
    for path in paths:
        response = tpo_client.get(path)
        assert response.status_code == 200, path


def test_all_admin_pages_render(admin_client, seed):
    paths = [
        "/admin/dashboard",
        "/admin/students",
        f"/admin/students/{seed.student_user.id}",
        f"/admin/students/{seed.student_user.id}/edit",
        "/admin/tpos",
        "/admin/tpos/new",
        f"/admin/tpos/{seed.tpo.id}/edit",
        "/admin/test-results",
        "/admin/statistics",
    ]
    for path in paths:
        response = admin_client.get(path)
        assert response.status_code == 200, path


def test_missing_rows_return_404(student_client, seed):
    assert student_client.get("/placements/999999").status_code == 404
    assert student_client.get("/student/applications/999999").status_code == 404
    assert student_client.get("/coding/999999").status_code == 404
    assert student_client.get("/aptitude/result/999999").status_code == 404


def test_health_endpoint_reports_database(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.get_json()["database"] == "ok"
