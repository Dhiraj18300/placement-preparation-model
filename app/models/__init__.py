"""Import every model so that SQLAlchemy and Flask-Migrate see the full schema."""
from app.models.application import Application, ApplicationStatusHistory
from app.models.company import Company
from app.models.notification import Notification
from app.models.placement import (
    EligibleBranch,
    EligibilityCriteria,
    PlacementDrive,
    RequiredSkill,
)
from app.models.question import (
    AptitudeQuestion,
    BookmarkedQuestion,
    CodingQuestion,
    CompletedCodingQuestion,
)
from app.models.student import Resume, StudentProfile, StudentSkill
from app.models.test import StudentAnswer, Test, TestAttempt, TestQuestion
from app.models.user import User

__all__ = [
    "User",
    "StudentProfile",
    "StudentSkill",
    "Resume",
    "Company",
    "PlacementDrive",
    "EligibilityCriteria",
    "EligibleBranch",
    "RequiredSkill",
    "Application",
    "ApplicationStatusHistory",
    "AptitudeQuestion",
    "Test",
    "TestQuestion",
    "TestAttempt",
    "StudentAnswer",
    "CodingQuestion",
    "BookmarkedQuestion",
    "CompletedCodingQuestion",
    "Notification",
]
