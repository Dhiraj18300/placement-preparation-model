"""Student academic profile, skills and resume models."""
from app.constants import SKILL_CATEGORY_PROGRAMMING, SKILL_CATEGORY_TECHNICAL
from app.extensions import db
from app.models.base import TimestampMixin, utcnow


class StudentProfile(TimestampMixin, db.Model):
    __tablename__ = "student_profiles"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    phone = db.Column(db.String(20), nullable=True)
    college_name = db.Column(db.String(180), nullable=True)
    usn = db.Column(db.String(40), nullable=True, unique=True, index=True)
    branch = db.Column(db.String(20), nullable=True, index=True)
    cgpa = db.Column(db.Numeric(4, 2), nullable=True)
    tenth_percentage = db.Column(db.Numeric(5, 2), nullable=True)
    twelfth_percentage = db.Column(db.Numeric(5, 2), nullable=True)
    graduation_year = db.Column(db.Integer, nullable=True, index=True)
    active_backlogs = db.Column(db.Integer, nullable=False, default=0)
    previous_backlogs = db.Column(db.Integer, nullable=False, default=0)

    user = db.relationship("User", back_populates="profile")
    skills = db.relationship(
        "StudentSkill",
        back_populates="profile",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="selectin",
    )
    resumes = db.relationship(
        "Resume",
        back_populates="student_profile",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="selectin",
    )
    applications = db.relationship(
        "Application",
        back_populates="student",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    test_attempts = db.relationship(
        "TestAttempt",
        back_populates="student",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    # ---------------------------------------------------------------- skills
    @property
    def technical_skills(self):
        return [s.name for s in self.skills if s.category == SKILL_CATEGORY_TECHNICAL]

    @property
    def programming_languages(self):
        return [
            s.name for s in self.skills if s.category == SKILL_CATEGORY_PROGRAMMING
        ]

    @property
    def all_skill_names(self) -> list[str]:
        return [s.name for s in self.skills]

    # --------------------------------------------------------------- resume
    @property
    def active_resume(self):
        for resume in self.resumes:
            if resume.is_active:
                return resume
        return None

    # ---------------------------------------------------------- completion
    _COMPLETION_FIELDS = (
        ("Full name", lambda p: p.user.full_name),
        ("Email", lambda p: p.user.email),
        ("Phone", lambda p: p.phone),
        ("College", lambda p: p.college_name),
        ("USN", lambda p: p.usn),
        ("Branch", lambda p: p.branch),
        ("CGPA", lambda p: p.cgpa is not None),
        ("10th percentage", lambda p: p.tenth_percentage is not None),
        ("12th percentage", lambda p: p.twelfth_percentage is not None),
        ("Graduation year", lambda p: p.graduation_year is not None),
        ("At least one skill", lambda p: bool(p.skills)),
        ("Resume uploaded", lambda p: p.active_resume is not None),
    )

    @property
    def missing_profile_fields(self) -> list[str]:
        missing = []
        for label, getter in self._COMPLETION_FIELDS:
            value = getter(self)
            if value is None or value == "" or value is False:
                missing.append(label)
        return missing

    @property
    def profile_completion(self) -> int:
        total = len(self._COMPLETION_FIELDS)
        completed = total - len(self.missing_profile_fields)
        return round(completed * 100 / total)

    def has_skills(self, required_names) -> list[str]:
        """Return required skills that the student does *not* have."""
        have = {_normalize_skill(name) for name in self.all_skill_names}
        return [
            name for name in required_names if _normalize_skill(name) not in have
        ]

    def __repr__(self) -> str:  # pragma: no cover
        return f"<StudentProfile {self.usn or self.user_id}>"


class StudentSkill(db.Model):
    __tablename__ = "student_skills"
    __table_args__ = (
        db.UniqueConstraint(
            "profile_id", "name", "category", name="uq_student_skill"
        ),
        db.Index("ix_student_skills_profile_category", "profile_id", "category"),
    )

    id = db.Column(db.Integer, primary_key=True)
    profile_id = db.Column(
        db.Integer,
        db.ForeignKey("student_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    name = db.Column(db.String(80), nullable=False)
    category = db.Column(db.String(20), nullable=False)

    profile = db.relationship("StudentProfile", back_populates="skills")


class Resume(db.Model):
    __tablename__ = "resumes"

    id = db.Column(db.Integer, primary_key=True)
    student_profile_id = db.Column(
        db.Integer,
        db.ForeignKey("student_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    stored_filename = db.Column(db.String(255), nullable=False, unique=True)
    original_filename = db.Column(db.String(255), nullable=False)
    mime_type = db.Column(db.String(120), nullable=False)
    file_size = db.Column(db.Integer, nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True, index=True)
    uploaded_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    student_profile = db.relationship("StudentProfile", back_populates="resumes")


def _normalize_skill(value: str) -> str:
    """Case/punctuation-insensitive skill normalisation with small aliases."""
    aliases = {
        "c++": "cpp",
        "c#": "csharp",
        "js": "javascript",
        "mysql": "sql",
        "postgresql": "sql",
        "postgres": "sql",
        "nodejs": "node",
        "node.js": "node",
        "reactjs": "react",
        "react.js": "react",
    }
    cleaned = "".join(ch for ch in value.strip().lower() if ch.isalnum() or ch in "+#")
    return aliases.get(cleaned, cleaned)
