"""Reusable WTForms validators."""
from email_validator import EmailNotValidError, validate_email
from wtforms.validators import ValidationError


class PortalEmail:
    """Validate an email address without DNS checks.

    ``test_environment=True`` permits reserved domains such as
    ``student.test`` for local and automated-test accounts, while the
    syntax and length rules of the email-validator library still apply.
    """

    def __init__(self, message: str = "Enter a valid email address."):
        self.message = message

    def __call__(self, form, field):
        value = (field.data or "").strip()
        if not value:
            return
        try:
            validate_email(
                value,
                check_deliverability=False,
                test_environment=True,
            )
        except EmailNotValidError as exc:
            raise ValidationError(self.message) from exc
