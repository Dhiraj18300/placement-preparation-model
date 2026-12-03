"""Admin account-management forms."""
from flask_wtf import FlaskForm
from wtforms import BooleanField, PasswordField, StringField, SubmitField
from wtforms.validators import (
    DataRequired,
    EqualTo,
    Length,
    Regexp,
    ValidationError,
)

from app.auth.forms import PASSWORD_MESSAGE, PASSWORD_PATTERN
from app.models import User
from app.validators import PortalEmail


class AccountEditForm(FlaskForm):
    full_name = StringField(
        "Full name",
        validators=[DataRequired(), Length(min=2, max=120)],
        filters=[lambda value: " ".join(value.split()) if value else value],
    )
    email = StringField(
        "Email address",
        validators=[DataRequired(), PortalEmail(), Length(max=255)],
        filters=[lambda value: value.strip().lower() if value else value],
    )
    is_active = BooleanField("Account active", default=True)
    submit = SubmitField("Save account")

    def __init__(self, *args, user: User | None = None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user

    def validate_email(self, field):
        query = User.query.filter(User.email == field.data.lower())
        if self.user:
            query = query.filter(User.id != self.user.id)
        if query.first():
            raise ValidationError("This email is already used by another account.")


class TpoCreateForm(FlaskForm):
    full_name = StringField(
        "Full name",
        validators=[DataRequired(), Length(min=2, max=120)],
        filters=[lambda value: " ".join(value.split()) if value else value],
    )
    email = StringField(
        "Email address",
        validators=[DataRequired(), PortalEmail(), Length(max=255)],
        filters=[lambda value: value.strip().lower() if value else value],
    )
    password = PasswordField(
        "Temporary password",
        validators=[DataRequired(), Regexp(PASSWORD_PATTERN, message=PASSWORD_MESSAGE)],
    )
    confirm_password = PasswordField(
        "Confirm password",
        validators=[DataRequired(), EqualTo("password", message="Passwords must match.")],
    )
    submit = SubmitField("Create TPO account")

    def validate_email(self, field):
        if User.query.filter(User.email == field.data.lower()).first():
            raise ValidationError("An account with this email already exists.")
