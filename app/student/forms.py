"""Student profile and resume forms."""
import re

from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileField, FileRequired
from wtforms import (
    DecimalField,
    IntegerField,
    SelectField,
    StringField,
    SubmitField,
    TextAreaField,
)
from wtforms.validators import (
    InputRequired,
    Length,
    NumberRange,
    Optional,
    Regexp,
    ValidationError,
)

from app.constants import BRANCHES
from app.models import StudentProfile, User
from app.validators import PortalEmail


class ProfileForm(FlaskForm):
    full_name = StringField(
        "Full name",
        validators=[InputRequired(), Length(min=2, max=120)],
        filters=[lambda value: " ".join(value.split()) if value else value],
    )
    email = StringField(
        "Email address",
        validators=[InputRequired(), PortalEmail(), Length(max=255)],
        filters=[lambda value: value.strip().lower() if value else value],
    )
    phone = StringField(
        "Phone number",
        validators=[
            Optional(),
            Regexp(
                r"^[0-9+\-\s()]{7,20}$",
                message="Enter a valid phone number (7-20 digits/symbols).",
            ),
        ],
    )
    college_name = StringField("College name", validators=[Optional(), Length(max=180)])
    usn = StringField("USN / Student ID", validators=[Optional(), Length(max=40)])
    branch = SelectField(
        "Branch",
        choices=[("", "Select branch")] + [(branch, branch) for branch in BRANCHES],
        validators=[Optional()],
    )
    cgpa = DecimalField(
        "CGPA (out of 10)",
        places=2,
        validators=[Optional(), NumberRange(min=0, max=10)],
    )
    tenth_percentage = DecimalField(
        "10th percentage",
        places=2,
        validators=[Optional(), NumberRange(min=0, max=100)],
    )
    twelfth_percentage = DecimalField(
        "12th / Diploma percentage",
        places=2,
        validators=[Optional(), NumberRange(min=0, max=100)],
    )
    graduation_year = IntegerField(
        "Graduation year",
        validators=[Optional(), NumberRange(min=2000, max=2100)],
    )
    active_backlogs = IntegerField(
        "Active backlogs",
        default=0,
        validators=[InputRequired(), NumberRange(min=0, max=50)],
    )
    previous_backlogs = IntegerField(
        "Previous backlogs",
        default=0,
        validators=[InputRequired(), NumberRange(min=0, max=50)],
    )
    technical_skills = TextAreaField(
        "Technical skills",
        validators=[Optional(), Length(max=1000)],
        description="Comma-separated, e.g. DBMS, Operating Systems, SQL",
    )
    programming_languages = TextAreaField(
        "Programming languages",
        validators=[Optional(), Length(max=1000)],
        description="Comma-separated, e.g. Python, Java, C++",
    )
    submit = SubmitField("Save profile")

    def __init__(self, *args, profile: StudentProfile | None = None, **kwargs):
        super().__init__(*args, **kwargs)
        self.profile = profile

    def validate_email(self, field):
        query = User.query.filter(User.email == field.data.lower())
        if self.profile:
            query = query.filter(User.id != self.profile.user_id)
        if query.first():
            raise ValidationError("This email is already used by another account.")

    def validate_usn(self, field):
        if not field.data:
            return
        query = StudentProfile.query.filter(StudentProfile.usn == field.data.strip())
        if self.profile:
            query = query.filter(StudentProfile.id != self.profile.id)
        if query.first():
            raise ValidationError("This USN is already registered.")

    def validate_active_backlogs(self, field):
        if field.data is not None and field.data < 0:
            raise ValidationError("Backlogs cannot be negative.")

    def validate_previous_backlogs(self, field):
        if field.data is not None and field.data < 0:
            raise ValidationError("Backlogs cannot be negative.")


class ResumeUploadForm(FlaskForm):
    resume = FileField(
        "Resume file",
        validators=[
            FileRequired(message="Choose a PDF or DOCX file."),
            FileAllowed(["pdf", "docx"], "Only PDF and DOCX files are allowed."),
        ],
    )
    submit = SubmitField("Upload resume")
