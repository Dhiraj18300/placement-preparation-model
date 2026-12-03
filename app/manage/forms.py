"""Forms used by TPO/Admin management screens."""
import re
from datetime import date

from flask_wtf import FlaskForm
from wtforms import (
    BooleanField,
    DateField,
    DecimalField,
    IntegerField,
    SelectField,
    SelectMultipleField,
    StringField,
    SubmitField,
    TextAreaField,
)
from wtforms.validators import (
    DataRequired,
    InputRequired,
    Length,
    NumberRange,
    Optional,
    URL,
    ValidationError,
)

from app.constants import (
    APTITUDE_CATEGORIES,
    APPLICATION_STATUS_ORDER,
    BRANCHES,
    CODING_TOPICS,
    DIFFICULTIES,
    NOTIFICATION_CATEGORIES,
    DriveStatus,
)
from app.models import Company


class CompanyForm(FlaskForm):
    name = StringField(
        "Company name",
        validators=[DataRequired(), Length(min=2, max=150)],
        filters=[lambda value: " ".join(value.split()) if value else value],
    )
    industry = StringField("Industry", validators=[Optional(), Length(max=120)])
    website = StringField(
        "Website",
        validators=[Optional(), URL(message="Enter a full URL, e.g. https://company.com"), Length(max=255)],
    )
    description = TextAreaField(
        "Company description", validators=[Optional(), Length(max=5000)]
    )
    submit = SubmitField("Save company")

    def __init__(self, *args, current_company_id=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.current_company_id = current_company_id

    def validate_name(self, field):
        query = Company.query.filter(Company.name == field.data)
        if self.current_company_id:
            query = query.filter(Company.id != self.current_company_id)
        if query.first():
            raise ValidationError("A company with this name already exists.")


class DriveForm(FlaskForm):
    company_id = SelectField(
        "Company",
        coerce=int,
        validators=[InputRequired(message="Select a company.")],
        validate_choice=True,
    )
    job_role = StringField(
        "Job role", validators=[DataRequired(), Length(min=2, max=150)]
    )
    package_lpa = DecimalField(
        "Package (CTC in LPA)",
        places=2,
        validators=[Optional(), NumberRange(min=0, max=100)],
    )
    location = StringField("Job location", validators=[Optional(), Length(max=150)])
    openings = IntegerField(
        "Openings", validators=[Optional(), NumberRange(min=1, max=10000)]
    )
    job_description = TextAreaField(
        "Job description", validators=[Optional(), Length(max=8000)]
    )
    status = SelectField(
        "Drive status",
        choices=[(status.value, status.value) for status in DriveStatus],
        validators=[DataRequired()],
    )
    application_open_date = DateField(
        "Applications open on", format="%Y-%m-%d", validators=[DataRequired()]
    )
    application_deadline = DateField(
        "Application deadline", format="%Y-%m-%d", validators=[DataRequired()]
    )

    branches = SelectMultipleField(
        "Eligible branches",
        choices=[(branch, branch) for branch in BRANCHES],
        validators=[DataRequired(message="Select at least one eligible branch.")],
        coerce=str,
    )
    required_skills = StringField(
        "Required skills",
        validators=[Optional(), Length(max=1000)],
        description="Comma-separated. Leave blank if no specific skills are required.",
    )

    min_cgpa = DecimalField(
        "Minimum CGPA",
        places=2,
        validators=[Optional(), NumberRange(min=0, max=10)],
    )
    max_active_backlogs = IntegerField(
        "Maximum active backlogs",
        validators=[Optional(), NumberRange(min=0, max=50)],
    )
    max_previous_backlogs = IntegerField(
        "Maximum previous backlogs",
        validators=[Optional(), NumberRange(min=0, max=50)],
    )
    min_tenth_percentage = DecimalField(
        "Minimum 10th percentage",
        places=2,
        validators=[Optional(), NumberRange(min=0, max=100)],
    )
    min_twelfth_percentage = DecimalField(
        "Minimum 12th / Diploma percentage",
        places=2,
        validators=[Optional(), NumberRange(min=0, max=100)],
    )
    graduation_year = IntegerField(
        "Graduation year",
        validators=[Optional(), NumberRange(min=2000, max=2100)],
    )
    submit = SubmitField("Save placement drive")

    def validate_application_deadline(self, field):
        if self.application_open_date.data and field.data:
            if field.data < self.application_open_date.data:
                raise ValidationError("Deadline cannot be before the opening date.")

    def validate_status(self, field):
        if field.data == DriveStatus.PUBLISHED.value and self.application_deadline.data:
            if self.application_deadline.data < date.today():
                raise ValidationError(
                    "A drive with a past deadline cannot be published. Update the deadline or close it."
                )

    def validate_branches(self, field):
        if not field.data:
            raise ValidationError("Select at least one eligible branch.")


class AptitudeQuestionForm(FlaskForm):
    category = SelectField(
        "Category",
        choices=[(category, category) for category in APTITUDE_CATEGORIES],
        validators=[DataRequired()],
    )
    question_text = TextAreaField(
        "Question", validators=[DataRequired(), Length(min=5, max=5000)]
    )
    option_a = StringField("Option A", validators=[DataRequired(), Length(max=500)])
    option_b = StringField("Option B", validators=[DataRequired(), Length(max=500)])
    option_c = StringField("Option C", validators=[DataRequired(), Length(max=500)])
    option_d = StringField("Option D", validators=[DataRequired(), Length(max=500)])
    correct_option = SelectField(
        "Correct option",
        choices=[("A", "A"), ("B", "B"), ("C", "C"), ("D", "D")],
        validators=[DataRequired()],
    )
    difficulty = SelectField(
        "Difficulty",
        choices=[(difficulty, difficulty) for difficulty in DIFFICULTIES],
        validators=[DataRequired()],
    )
    explanation = TextAreaField(
        "Explanation (shown after submission)",
        validators=[Optional(), Length(max=3000)],
    )
    is_active = BooleanField("Active (available for tests)", default=True)
    submit = SubmitField("Save question")


class TestForm(FlaskForm):
    title = StringField(
        "Test title", validators=[DataRequired(), Length(min=3, max=180)]
    )
    category = SelectField(
        "Category",
        choices=[(category, category) for category in APTITUDE_CATEGORIES],
        validators=[DataRequired()],
    )
    duration_minutes = IntegerField(
        "Duration (minutes)",
        default=15,
        validators=[InputRequired(), NumberRange(min=1, max=180)],
    )
    description = TextAreaField(
        "Description", validators=[Optional(), Length(max=2000)]
    )
    question_ids = SelectMultipleField(
        "Questions",
        coerce=int,
        validators=[DataRequired(message="Select at least one question.")],
    )
    is_active = BooleanField("Active (visible to students)", default=True)
    submit = SubmitField("Save test")

    def validate_question_ids(self, field):
        if not field.data:
            raise ValidationError("Select at least one question.")
        from app.models import AptitudeQuestion

        questions = AptitudeQuestion.query.filter(
            AptitudeQuestion.id.in_(field.data)
        ).all()
        if len(questions) != len(set(field.data)):
            raise ValidationError("One or more selected questions no longer exist.")
        if any(not question.is_active for question in questions):
            raise ValidationError("One or more selected questions are inactive.")
        if any(question.category != self.category.data for question in questions):
            raise ValidationError(
                "All questions in a test must belong to the selected category."
            )


class CodingQuestionForm(FlaskForm):
    title = StringField(
        "Problem title", validators=[DataRequired(), Length(min=3, max=180)]
    )
    description = TextAreaField(
        "Problem description", validators=[DataRequired(), Length(min=10, max=8000)]
    )
    input_format = TextAreaField(
        "Input format", validators=[Optional(), Length(max=2000)]
    )
    output_format = TextAreaField(
        "Output format", validators=[Optional(), Length(max=2000)]
    )
    sample_input = TextAreaField(
        "Sample input", validators=[Optional(), Length(max=2000)]
    )
    sample_output = TextAreaField(
        "Sample output", validators=[Optional(), Length(max=2000)]
    )
    difficulty = SelectField(
        "Difficulty",
        choices=[(difficulty, difficulty) for difficulty in DIFFICULTIES],
        validators=[DataRequired()],
    )
    topic = SelectField(
        "Topic",
        choices=[(topic, topic) for topic in CODING_TOPICS],
        validators=[DataRequired()],
    )
    practice_url = StringField(
        "External practice URL",
        validators=[
            Optional(),
            URL(message="Enter a full URL, e.g. https://leetcode.com/problems/..."),
            Length(max=500),
        ],
    )
    is_active = BooleanField("Active (visible to students)", default=True)
    submit = SubmitField("Save coding question")


class NotificationForm(FlaskForm):
    title = StringField(
        "Title", validators=[DataRequired(), Length(min=3, max=200)]
    )
    message = TextAreaField(
        "Message", validators=[DataRequired(), Length(min=3, max=2000)]
    )
    category = SelectField(
        "Category",
        choices=[(category, category) for category in NOTIFICATION_CATEGORIES],
        validators=[DataRequired()],
    )
    audience = SelectField("Audience", choices=[], validators=[DataRequired()])
    link = StringField(
        "Optional in-app link",
        validators=[Optional(), Length(max=500)],
        description="Relative link such as /placements/5",
    )
    submit = SubmitField("Send notification")

    def validate_link(self, field):
        if not field.data:
            return
        if not field.data.startswith("/") or field.data.startswith("//"):
            raise ValidationError("Use a same-site link starting with '/', not a full URL.")


class ApplicationStatusForm(FlaskForm):
    status = SelectField(
        "New status",
        choices=[(status.value, status.value) for status in APPLICATION_STATUS_ORDER],
        validators=[DataRequired()],
    )
    remarks = TextAreaField(
        "Remarks (optional)", validators=[Optional(), Length(max=500)]
    )
    submit = SubmitField("Update status")
