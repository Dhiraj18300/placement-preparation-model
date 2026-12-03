"""Shared pytest fixtures for PlacementPro.

Every test runs against an isolated in-memory SQLite database and a temporary
upload folder, so the development MySQL database and uploaded files are never
touched.
"""
from __future__ import annotations

import io
import zipfile
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from flask import g

from app import create_app
from app.constants import APTITUDE_CATEGORIES, ApplicationStatus, DriveStatus, Role
from app.extensions import db
from app.models import (
    AptitudeQuestion,
    CodingQuestion,
    Company,
    EligibilityCriteria,
    EligibleBranch,
    PlacementDrive,
    RequiredSkill,
    StudentProfile,
    StudentSkill,
    Test,
    TestQuestion,
    User,
)
from app.models.test import ATTEMPT_COMPLETED

PASSWORDS = {
    "admin": "Admin@12345",
    "tpo": "Tpo@12345",
    "student": "Student@123",
}

TEST_PDF = (
    b"%PDF-1.4\n"
    b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
    b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n"
    b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 300] >>\nendobj\n"
    b"trailer\n<< /Size 4 /Root 1 0 R >>\n%%EOF\n"
)


def make_docx_bytes(macro: bool = False) -> bytes:
    """Build a tiny structurally valid DOCX (or macro-enabled variant)."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>',
        )
        archive.writestr("word/document.xml", "<w:document/>")
        if macro:
            archive.writestr("word/vbaProject.bin", b"macro")
    return buffer.getvalue()


@pytest.fixture()
def app(tmp_path):
    application = create_app(
        "testing",
        {
            "UPLOAD_FOLDER": str(tmp_path / "uploads"),
            "ITEMS_PER_PAGE": 20,
            "WTF_CSRF_ENABLED": False,
            "SERVER_NAME": "localhost",
            "SECRET_KEY": "test-secret",
        },
    )
    # The fixture keeps one application context open for direct database
    # assertions. Flask-Login caches current_user on ``g``, which is normally
    # reset for every request context; clear it explicitly so independent test
    # clients keep independent signed-cookie sessions.
    def clear_login_cache():
        g.pop("_login_user", None)

    application.before_request_funcs.setdefault(None, []).insert(0, clear_login_cache)

    with application.app_context():
        db.create_all()
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def make_user():
    def _make_user(
        email: str,
        role: Role = Role.STUDENT,
        password: str = PASSWORDS["student"],
        full_name: str | None = None,
        active: bool = True,
    ) -> User:
        user = User(
            full_name=full_name or email.split("@")[0].replace(".", " ").title(),
            email=email.lower(),
            role=role,
            is_active=active,
        )
        user.set_password(password)
        db.session.add(user)
        db.session.flush()
        return user

    return _make_user


def _make_drive(
    company: Company,
    created_by: User,
    job_role: str,
    *,
    status: DriveStatus = DriveStatus.PUBLISHED,
    open_offset: int = -5,
    deadline_offset: int = 10,
    min_cgpa: float = 7.0,
    branches: tuple[str, ...] = ("CSE", "ISE"),
    skills: tuple[str, ...] = ("Python",),
) -> PlacementDrive:
    today = date.today()
    drive = PlacementDrive(
        company=company,
        job_role=job_role,
        package_lpa=12.5,
        location="Bengaluru",
        job_description="Build reliable software with a collaborative team.",
        openings=5,
        status=status,
        application_open_date=today + timedelta(days=open_offset),
        application_deadline=today + timedelta(days=deadline_offset),
        created_by_id=created_by.id,
    )
    drive.eligibility = EligibilityCriteria(
        min_cgpa=min_cgpa,
        max_active_backlogs=0,
        max_previous_backlogs=1,
        min_tenth_percentage=70,
        min_twelfth_percentage=70,
        graduation_year=2027,
    )
    drive.branches = [EligibleBranch(branch=name) for name in branches]
    drive.required_skills = [RequiredSkill(skill_name=name) for name in skills]
    db.session.add(drive)
    db.session.flush()
    return drive


@pytest.fixture()
def seed(app, make_user):
    """Create one coherent set of accounts, drives, tests and questions."""
    admin = make_user(
        "admin@placementpro.test", Role.ADMIN, PASSWORDS["admin"], "Portal Admin"
    )
    tpo = make_user("tpo@placementpro.test", Role.TPO, PASSWORDS["tpo"], "Priya Menon")

    student_user = make_user(
        "aarav@student.test", Role.STUDENT, PASSWORDS["student"], "Aarav Sharma"
    )
    student = StudentProfile(
        user=student_user,
        phone="9876543210",
        college_name="RV Institute of Technology",
        usn="1RV22CS001",
        branch="CSE",
        cgpa=8.5,
        tenth_percentage=88,
        twelfth_percentage=86,
        graduation_year=2027,
        active_backlogs=0,
        previous_backlogs=0,
    )
    student.skills = [
        StudentSkill(name="Python", category="Programming"),
        StudentSkill(name="SQL", category="Technical"),
        StudentSkill(name="DBMS", category="Technical"),
        StudentSkill(name="DSA", category="Technical"),
    ]
    db.session.add(student)

    other_user = make_user(
        "diya@student.test", Role.STUDENT, PASSWORDS["student"], "Diya Nair"
    )
    other_student = StudentProfile(
        user=other_user,
        phone="9876500000",
        college_name="RV Institute of Technology",
        usn="1RV22ME002",
        branch="ME",
        cgpa=6.0,
        tenth_percentage=65,
        twelfth_percentage=68,
        graduation_year=2027,
        active_backlogs=1,
        previous_backlogs=2,
    )
    db.session.add(other_student)

    company = Company(
        name="Acme Corp",
        industry="Software",
        website="https://acme.example",
        description="A product engineering company.",
    )
    db.session.add(company)
    db.session.flush()

    open_drive = _make_drive(company, tpo, "Software Engineer")
    high_cgpa_drive = _make_drive(
        company, tpo, "Research Engineer", min_cgpa=9.5, skills=()
    )
    expired_drive = _make_drive(
        company,
        tpo,
        "Expired Backend Role",
        open_offset=-40,
        deadline_offset=-2,
    )
    draft_drive = _make_drive(
        company,
        tpo,
        "Draft Data Role",
        status=DriveStatus.DRAFT,
        open_offset=1,
        deadline_offset=20,
    )

    questions = {}
    tests = {}
    for category in APTITUDE_CATEGORIES:
        question = AptitudeQuestion(
            category=category,
            question_text=f"Sample {category} question?",
            option_a="Correct option",
            option_b="Wrong option B",
            option_c="Wrong option C",
            option_d="Wrong option D",
            correct_option="A",
            explanation=f"SECRET-EXPLANATION-{category}",
            difficulty="Easy",
            is_active=True,
            created_by_id=tpo.id,
        )
        db.session.add(question)
        db.session.flush()
        test = Test(
            title=f"{category} Basics",
            category=category,
            description="A short practice test.",
            duration_minutes=15,
            is_active=True,
            created_by_id=tpo.id,
        )
        test.questions.append(TestQuestion(question=question))
        db.session.add(test)
        db.session.flush()
        questions[category] = question
        tests[category] = test

    coding_questions = []
    for index, (title, difficulty, topic) in enumerate(
        [
            ("Two Sum", "Easy", "Arrays"),
            ("Longest Substring", "Medium", "Strings"),
            ("Merge Sort", "Medium", "Sorting"),
            ("Edit Distance", "Hard", "Dynamic Programming"),
        ]
    ):
        question = CodingQuestion(
            title=title,
            description=f"Solve the {title} problem and compare the sample output.",
            input_format="First line: n",
            output_format="Print the answer.",
            sample_input="5",
            sample_output="10",
            difficulty=difficulty,
            topic=topic,
            practice_url=f"https://example.test/problems/{index}",
            is_active=True,
            created_by_id=tpo.id,
        )
        db.session.add(question)
        coding_questions.append(question)
    db.session.add(
        CodingQuestion(
            title="Hidden Inactive Problem",
            description="This inactive problem should never be listed.",
            difficulty="Easy",
            topic="Arrays",
            is_active=False,
        )
    )

    db.session.commit()
    return SimpleNamespace(
        admin=admin,
        tpo=tpo,
        student_user=student_user,
        student=student,
        other_user=other_user,
        other_student=other_student,
        company=company,
        open_drive=open_drive,
        high_cgpa_drive=high_cgpa_drive,
        expired_drive=expired_drive,
        draft_drive=draft_drive,
        questions=questions,
        tests=tests,
        coding_questions=coding_questions,
        quantitative_test=tests["Quantitative Aptitude"],
        quantitative_question=questions["Quantitative Aptitude"],
        passwords=PASSWORDS,
    )


def login(client, email: str, password: str, portal: str = "student"):
    return client.post(
        f"/auth/login?portal={portal}",
        data={"email": email, "password": password},
        follow_redirects=False,
    )


@pytest.fixture()
def student_client(app, seed):
    client = app.test_client()
    response = login(client, seed.student_user.email, seed.passwords["student"])
    assert response.status_code == 302
    return client


@pytest.fixture()
def other_student_client(app, seed):
    client = app.test_client()
    response = login(client, seed.other_user.email, seed.passwords["student"])
    assert response.status_code == 302
    return client


@pytest.fixture()
def tpo_client(app, seed):
    client = app.test_client()
    response = login(client, seed.tpo.email, seed.passwords["tpo"], portal="staff")
    assert response.status_code == 302
    return client


@pytest.fixture()
def admin_client(app, seed):
    client = app.test_client()
    response = login(client, seed.admin.email, seed.passwords["admin"], portal="staff")
    assert response.status_code == 302
    return client
