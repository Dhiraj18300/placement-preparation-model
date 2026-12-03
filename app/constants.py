"""Shared constants used by models, forms and templates."""
from enum import Enum

BRANCHES = [
    "CSE",
    "ISE",
    "ECE",
    "EEE",
    "ME",
    "CIVIL",
    "AIML",
    "DS",
    "OTHER",
]

APTITUDE_CATEGORIES = [
    "Quantitative Aptitude",
    "Logical Reasoning",
    "Verbal Ability",
    "Technical MCQ",
]

DIFFICULTIES = ["Easy", "Medium", "Hard"]

CODING_TOPICS = [
    "Arrays",
    "Strings",
    "Sorting",
    "Searching",
    "Recursion",
    "Linked Lists",
    "Dynamic Programming",
]

SKILL_CATEGORY_TECHNICAL = "Technical"
SKILL_CATEGORY_PROGRAMMING = "Programming"


class Role(Enum):
    STUDENT = "student"
    TPO = "tpo"
    ADMIN = "admin"


class DriveStatus(Enum):
    DRAFT = "Draft"
    PUBLISHED = "Published"
    CLOSED = "Closed"


class ApplicationStatus(Enum):
    APPLIED = "Applied"
    SHORTLISTED = "Shortlisted"
    APTITUDE_TEST = "Aptitude Test"
    TECHNICAL_INTERVIEW = "Technical Interview"
    HR_INTERVIEW = "HR Interview"
    SELECTED = "Selected"
    REJECTED = "Rejected"


APPLICATION_STATUS_ORDER = list(ApplicationStatus)

# Application statuses considered "in progress" (for statistics)
ACTIVE_APPLICATION_STATUSES = [
    ApplicationStatus.APPLIED,
    ApplicationStatus.SHORTLISTED,
    ApplicationStatus.APTITUDE_TEST,
    ApplicationStatus.TECHNICAL_INTERVIEW,
    ApplicationStatus.HR_INTERVIEW,
]

NOTIFICATION_CATEGORIES = [
    "Placement Drive",
    "Deadline",
    "Application",
    "Aptitude Test",
    "Coding Practice",
    "Announcement",
]
