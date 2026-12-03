"""Authentication, registration, session and role-access tests."""
import pytest
from flask_login.utils import encode_cookie

from app.constants import Role
from app.extensions import db
from app.models import StudentProfile, User
from tests.conftest import PASSWORDS, login


@pytest.mark.parametrize(
    ("email", "password", "portal", "location"),
    [
        (
            "aarav@student.test",
            PASSWORDS["student"],
            "student",
            "/student/dashboard",
        ),
        ("tpo@placementpro.test", PASSWORDS["tpo"], "staff", "/tpo/dashboard"),
        ("admin@placementpro.test", PASSWORDS["admin"], "staff", "/admin/dashboard"),
    ],
)
def test_login_redirects_each_role_to_its_dashboard(
    app, seed, email, password, portal, location
):
    client = app.test_client()
    response = login(client, email, password, portal)
    assert response.status_code == 302
    assert response.headers["Location"].endswith(location)


def test_login_rejects_wrong_password(app, seed):
    client = app.test_client()
    response = login(client, seed.student_user.email, "WrongPass1")
    assert response.status_code == 200
    assert b"Invalid email or password" in response.data
    assert b"Student sign in" in response.data


def test_inactive_account_cannot_login(app, seed):
    seed.other_user.is_active = False
    db.session.commit()
    client = app.test_client()
    response = login(client, seed.other_user.email, seed.passwords["student"])
    assert response.status_code == 200
    assert b"deactivated" in response.data


def test_email_login_is_case_insensitive(app, seed):
    client = app.test_client()
    response = login(client, "AARAV@STUDENT.TEST", seed.passwords["student"])
    assert response.status_code == 302


def test_registration_creates_hashed_student_account(app):
    client = app.test_client()
    response = client.post(
        "/auth/register",
        data={
            "full_name": "New Student",
            "email": "new.student@student.test",
            "password": "NewPass123",
            "confirm_password": "NewPass123",
        },
        follow_redirects=False,
    )
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/auth/login?portal=student")

    user = User.query.filter_by(email="new.student@student.test").one()
    assert user.role == Role.STUDENT
    assert user.password_hash != "NewPass123"
    assert user.check_password("NewPass123")
    assert user.profile is not None
    assert StudentProfile.query.filter_by(user_id=user.id).count() == 1


def test_registration_rejects_weak_password(app):
    response = app.test_client().post(
        "/auth/register",
        data={
            "full_name": "Weak Password",
            "email": "weak@student.test",
            "password": "abcdefgh",
            "confirm_password": "abcdefgh",
        },
    )
    assert response.status_code == 200
    assert User.query.filter_by(email="weak@student.test").first() is None
    assert b"uppercase letter" in response.data


def test_registration_rejects_duplicate_email(app, seed):
    response = app.test_client().post(
        "/auth/register",
        data={
            "full_name": "Duplicate Person",
            "email": seed.student_user.email,
            "password": "NewPass123",
            "confirm_password": "NewPass123",
        },
    )
    assert response.status_code == 200
    assert User.query.filter_by(email=seed.student_user.email).count() == 1


def test_logout_requires_post_and_clears_session(app, student_client):
    assert student_client.get("/auth/logout").status_code == 405
    response = student_client.post("/auth/logout", follow_redirects=False)
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/auth/login?portal=student")
    assert student_client.get("/student/dashboard").status_code == 302


def test_login_next_url_ignores_external_redirect(app, seed):
    client = app.test_client()
    response = client.post(
        "/auth/login?next=https://evil.example/steal",
        data={"email": seed.student_user.email, "password": seed.passwords["student"]},
        follow_redirects=False,
    )
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/student/dashboard")


def test_anonymous_users_are_redirected_to_login(app):
    response = app.test_client().get("/student/dashboard")
    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]
    assert "portal=student" in response.headers["Location"]


def test_student_session_does_not_grant_staff_pages(student_client):
    for path in (
        "/tpo/dashboard",
        "/admin/dashboard",
        "/admin/students",
        "/manage/companies",
        "/manage/applications",
    ):
        response = student_client.get(path)
        assert response.status_code == 302, path
        assert "portal=staff" in response.headers["Location"], path


def test_tpo_cannot_access_admin_pages_but_can_still_use_student_login(tpo_client):
    for path in (
        "/admin/dashboard",
        "/admin/students",
        "/admin/test-results",
    ):
        assert tpo_client.get(path).status_code == 403, path

    for path in ("/student/dashboard", "/student/profile"):
        response = tpo_client.get(path)
        assert response.status_code == 302, path
        assert "portal=student" in response.headers["Location"], path


def test_admin_can_access_staff_management_but_not_role_dashboards(admin_client):
    assert admin_client.get("/manage/companies").status_code == 200
    assert admin_client.get("/manage/applications").status_code == 200
    assert admin_client.get("/tpo/dashboard").status_code == 403
    response = admin_client.get("/student/dashboard")
    assert response.status_code == 302
    assert "portal=student" in response.headers["Location"]


def test_authenticated_login_page_redirects_to_dashboard(app, student_client):
    response = student_client.get("/auth/login")
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/student/dashboard")


def test_authenticated_staff_login_page_redirects_to_staff_dashboard(admin_client):
    response = admin_client.get("/auth/login?portal=staff")
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/admin/dashboard")


def test_shared_pages_follow_the_only_signed_in_workspace(admin_client):
    root = admin_client.get("/")
    assert root.status_code == 302
    assert root.headers["Location"].endswith("/admin/dashboard")

    login_page = admin_client.get("/auth/login")
    assert login_page.status_code == 302
    assert login_page.headers["Location"].endswith("/admin/dashboard")


def test_student_and_staff_sessions_coexist_in_one_browser(app, seed):
    client = app.test_client()

    student_login = login(
        client, seed.student_user.email, seed.passwords["student"], portal="student"
    )
    staff_login = login(
        client, seed.admin.email, seed.passwords["admin"], portal="staff"
    )
    assert student_login.status_code == 302
    assert staff_login.status_code == 302

    assert client.get("/student/dashboard").status_code == 200
    assert client.get("/admin/dashboard").status_code == 200

    logout = client.post("/auth/logout?portal=student")
    assert logout.status_code == 302
    assert logout.headers["Location"].endswith("/auth/login?portal=student")

    assert client.get("/student/dashboard").status_code == 302
    assert client.get("/admin/dashboard").status_code == 200


def test_each_portal_rejects_accounts_from_the_other_role(app, seed):
    client = app.test_client()

    wrong_staff = login(
        client, seed.tpo.email, seed.passwords["tpo"], portal="student"
    )
    assert wrong_staff.status_code == 200
    assert b"staff sign-in tab" in wrong_staff.data
    assert client.get("/tpo/dashboard").status_code == 302

    wrong_student = login(
        client, seed.student_user.email, seed.passwords["student"], portal="staff"
    )
    assert wrong_student.status_code == 200
    assert b"student sign-in tab" in wrong_student.data
    assert client.get("/student/dashboard").status_code == 302


def test_legacy_remember_cookie_cannot_cross_portals(app, seed):
    client = app.test_client()
    client.set_cookie("remember_token", encode_cookie(str(seed.admin.id)))

    response = client.get("/student/dashboard")
    assert response.status_code == 302
    assert "portal=student" in response.headers["Location"]
    set_cookie_headers = response.headers.getlist("Set-Cookie")
    assert any(header.startswith("remember_token=;") for header in set_cookie_headers)
