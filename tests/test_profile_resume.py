"""Student profile, skills and secure resume upload/download tests."""
import io
from pathlib import Path

from app.extensions import db
from app.models import Resume, StudentProfile
from tests.conftest import TEST_PDF, make_docx_bytes


def _profile_payload(**overrides):
    payload = {
        "full_name": "Aarav Sharma",
        "email": "aarav@student.test",
        "phone": "9876543210",
        "college_name": "RV Institute of Technology",
        "usn": "1RV22CS001",
        "branch": "CSE",
        "cgpa": "8.50",
        "tenth_percentage": "88",
        "twelfth_percentage": "86",
        "graduation_year": "2027",
        "active_backlogs": "0",
        "previous_backlogs": "0",
        "technical_skills": "DBMS, SQL, Operating Systems",
        "programming_languages": "Python, Java, C++",
    }
    payload.update(overrides)
    return payload


def test_student_updates_profile_and_skills(student_client, seed):
    response = student_client.post(
        "/student/profile",
        data=_profile_payload(full_name="Aarav S Sharma"),
        follow_redirects=False,
    )
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/student/profile")

    db.session.refresh(seed.student_user)
    db.session.refresh(seed.student)
    assert seed.student_user.full_name == "Aarav S Sharma"
    assert seed.student.branch == "CSE"
    assert round(float(seed.student.cgpa), 2) == 8.5
    assert seed.student.graduation_year == 2027
    assert set(seed.student.technical_skills) == {
        "DBMS",
        "SQL",
        "Operating Systems",
    }
    assert set(seed.student.programming_languages) == {"Python", "Java", "C++"}
    assert seed.student.profile_completion > 0


def test_profile_rejects_duplicate_email(student_client, seed):
    response = student_client.post(
        "/student/profile",
        data=_profile_payload(email=seed.other_user.email),
    )
    assert response.status_code == 200
    assert b"already used by another account" in response.data
    db.session.refresh(seed.student_user)
    assert seed.student_user.email == "aarav@student.test"


def test_profile_rejects_duplicate_usn(student_client, seed):
    response = student_client.post(
        "/student/profile",
        data=_profile_payload(usn=seed.other_student.usn),
    )
    assert response.status_code == 200
    assert b"USN is already registered" in response.data


def test_profile_rejects_invalid_academic_values(student_client):
    response = student_client.post(
        "/student/profile",
        data=_profile_payload(cgpa="12.5", tenth_percentage="120"),
    )
    assert response.status_code == 200
    assert b"must be between 0 and 10" in response.data or b"between 0 and 100" in response.data


def test_valid_pdf_resume_upload_and_download_permissions(
    app, student_client, other_student_client, tpo_client, admin_client, seed
):
    response = student_client.post(
        "/student/resume",
        data={"resume": (io.BytesIO(TEST_PDF), "aarav-resume.pdf")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 302
    resume = Resume.query.filter_by(student_profile_id=seed.student.id).one()
    assert resume.is_active is True
    assert resume.mime_type == "application/pdf"
    assert resume.file_size == len(TEST_PDF)
    assert Path(app.config["UPLOAD_FOLDER"], resume.stored_filename).exists()

    owner = student_client.get(f"/student/resume/{resume.id}/download")
    assert owner.status_code == 200
    assert owner.mimetype == "application/pdf"
    assert owner.data.startswith(b"%PDF-")

    other = other_student_client.get(f"/student/resume/{resume.id}/download")
    assert other.status_code == 403

    for staff in (tpo_client, admin_client):
        assert (
            staff.get(
                f"/student/resume/{resume.id}/download?portal=staff"
            ).status_code
            == 200
        )

    anonymous = app.test_client().get(f"/student/resume/{resume.id}/download")
    assert anonymous.status_code == 302


def test_resume_upload_rejects_wrong_extension(student_client, seed):
    response = student_client.post(
        "/student/resume",
        data={"resume": (io.BytesIO(b"plain text"), "resume.txt")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"Only PDF and DOCX" in response.data
    assert Resume.query.filter_by(student_profile_id=seed.student.id).count() == 0


def test_resume_upload_rejects_fake_pdf_signature(student_client, seed):
    response = student_client.post(
        "/student/resume",
        data={"resume": (io.BytesIO(b"this is not a pdf"), "resume.pdf")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"does not look like a valid PDF" in response.data
    assert Resume.query.filter_by(student_profile_id=seed.student.id).count() == 0


def test_resume_upload_accepts_valid_docx(app, student_client, seed):
    response = student_client.post(
        "/student/resume",
        data={"resume": (io.BytesIO(make_docx_bytes()), "resume.docx")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 302
    resume = Resume.query.filter_by(student_profile_id=seed.student.id).one()
    assert resume.mime_type.endswith("wordprocessingml.document")
    assert Path(app.config["UPLOAD_FOLDER"], resume.stored_filename).exists()


def test_resume_upload_rejects_macro_docx(student_client, seed):
    response = student_client.post(
        "/student/resume",
        data={"resume": (io.BytesIO(make_docx_bytes(macro=True)), "resume.docx")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"Macro-enabled" in response.data
    assert Resume.query.filter_by(student_profile_id=seed.student.id).count() == 0


def test_new_resume_replaces_active_and_delete_removes_file(app, student_client, seed):
    for name in ("first.pdf", "second.pdf"):
        response = student_client.post(
            "/student/resume",
            data={"resume": (io.BytesIO(TEST_PDF), name)},
            content_type="multipart/form-data",
        )
        assert response.status_code == 302

    resumes = Resume.query.filter_by(student_profile_id=seed.student.id).all()
    assert len(resumes) == 2
    assert sum(1 for item in resumes if item.is_active) == 1
    active = next(item for item in resumes if item.is_active)
    active_path = Path(app.config["UPLOAD_FOLDER"], active.stored_filename)
    assert active_path.exists()

    response = student_client.post(f"/student/resume/{active.id}/delete")
    assert response.status_code == 302
    assert db.session.get(Resume, active.id) is None
    assert not active_path.exists()


def test_resume_delete_only_allows_own_record(
    app, student_client, other_student_client, seed
):
    student_client.post(
        "/student/resume",
        data={"resume": (io.BytesIO(TEST_PDF), "mine.pdf")},
        content_type="multipart/form-data",
    )
    resume = Resume.query.filter_by(student_profile_id=seed.student.id).one()
    assert other_student_client.post(f"/student/resume/{resume.id}/delete").status_code == 404
    assert db.session.get(Resume, resume.id) is not None
