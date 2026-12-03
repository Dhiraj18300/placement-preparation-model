"""Authentication forms."""
import re

from flask_wtf import FlaskForm
from wtforms import PasswordField, StringField, SubmitField
from wtforms.validators import (
    DataRequired,
    EqualTo,
    Length,
    Regexp,
    ValidationError,
)

from app.models import User
from app.validators import PortalEmail

PASSWORD_PATTERN = r"^(?=.*[a-z])(?=.*[A-Z])(?=.*\d).{8,128}$"
PASSWORD_MESSAGE = (
    "Password must be 8-128 characters and include an uppercase letter, "
    "a lowercase letter and a number."
)


class LoginForm(FlaskForm):
    email = StringField(
        "Email address",
        validators=[DataRequired(), PortalEmail(), Length(max=255)],
        filters=[lambda value: value.strip().lower() if value else value],
    )
    password = PasswordField("Password", validators=[DataRequired()])
    submit = SubmitField("Sign in")


class StudentRegistrationForm(FlaskForm):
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
        "Password",
        validators=[DataRequired(), Regexp(PASSWORD_PATTERN, message=PASSWORD_MESSAGE)],
    )
    confirm_password = PasswordField(
        "Confirm password",
        validators=[DataRequired(), EqualTo("password", message="Passwords must match.")],
    )
    submit = SubmitField("Create student account")

    def validate_email(self, field):
        if User.query.filter(User.email == field.data.lower()).first():
            raise ValidationError("An account with this email already exists.")
