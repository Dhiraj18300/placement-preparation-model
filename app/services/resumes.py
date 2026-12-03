"""Secure resume upload / delete helpers."""
import io
import uuid
import zipfile
from pathlib import Path

from flask import current_app
from werkzeug.datastructures import FileStorage
from werkzeug.utils import secure_filename

from app.extensions import db
from app.models import Resume, StudentProfile

PDF_MIME = "application/pdf"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
ALLOWED_MIMES = {PDF_MIME, DOCX_MIME}


class ResumeValidationError(ValueError):
    pass


def _inspect_and_read(file: FileStorage) -> tuple[str, str, bytes]:
    if not file or not file.filename:
        raise ResumeValidationError("Please choose a resume file to upload.")

    filename = secure_filename(file.filename)
    if "." not in filename:
        raise ResumeValidationError("The file must have a .pdf or .docx extension.")
    extension = filename.rsplit(".", 1)[1].lower()
    if extension not in current_app.config["ALLOWED_RESUME_EXTENSIONS"]:
        raise ResumeValidationError("Only PDF and DOCX resumes are accepted.")

    max_size = current_app.config["MAX_CONTENT_LENGTH"]
    data = file.stream.read(max_size + 1)
    if len(data) > max_size:
        raise ResumeValidationError(
            f"File is too large. Maximum allowed size is "
            f"{max_size // (1024 * 1024)} MB."
        )
    if not data:
        raise ResumeValidationError("The uploaded file is empty.")

    if extension == "pdf":
        if not data.startswith(b"%PDF-"):
            raise ResumeValidationError(
                "The file does not look like a valid PDF document."
            )
        mime = PDF_MIME
    else:
        if not data.startswith(b"PK\x03\x04"):
            raise ResumeValidationError(
                "The file does not look like a valid DOCX document."
            )
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                names = set(archive.namelist())
                if "[Content_Types].xml" not in names or not any(
                    name.startswith("word/") for name in names
                ):
                    raise ResumeValidationError(
                        "The file is not a valid Word (.docx) document."
                    )
                if any("vbaProject.bin" in name for name in names):
                    raise ResumeValidationError(
                        "Macro-enabled Word files are not accepted."
                    )
        except zipfile.BadZipFile as exc:
            raise ResumeValidationError(
                "The DOCX file appears to be corrupted."
            ) from exc
        mime = DOCX_MIME

    # Browsers sometimes report octet-stream; the signature check above is
    # authoritative. If a real MIME is provided it still has to be allowed.
    reported = (file.mimetype or "").lower()
    if reported and reported not in ALLOWED_MIMES and reported != "application/octet-stream":
        raise ResumeValidationError("The uploaded file type is not allowed.")

    return extension, mime, data


def save_resume(file: FileStorage, profile: StudentProfile) -> Resume:
    """Validate, store with a random name and make it the active resume."""
    extension, mime, data = _inspect_and_read(file)
    upload_dir = Path(current_app.config["UPLOAD_FOLDER"])
    upload_dir.mkdir(parents=True, exist_ok=True)

    stored_filename = f"{uuid.uuid4().hex}.{extension}"
    destination = upload_dir / stored_filename
    destination.write_bytes(data)

    try:
        for existing in profile.resumes:
            existing.is_active = False
        resume = Resume(
            student_profile_id=profile.id,
            stored_filename=stored_filename,
            original_filename=secure_filename(file.filename),
            mime_type=mime,
            file_size=len(data),
            is_active=True,
        )
        db.session.add(resume)
        db.session.flush()
        return resume
    except Exception:
        destination.unlink(missing_ok=True)
        raise


def delete_resume(resume: Resume) -> None:
    upload_dir = Path(current_app.config["UPLOAD_FOLDER"])
    path = upload_dir / resume.stored_filename
    db.session.delete(resume)
    db.session.flush()
    try:
        path.unlink(missing_ok=True)
    except OSError:
        # The database record is still removed; a stale file can be cleaned
        # manually without breaking the application.
        current_app.logger.warning("Could not delete resume file %s", path)
