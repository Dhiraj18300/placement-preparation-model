"""Company, placement drive and eligibility criteria models."""
from datetime import date

from app.constants import DriveStatus
from app.extensions import db
from app.models.base import TimestampMixin, utcnow


class PlacementDrive(TimestampMixin, db.Model):
    __tablename__ = "placement_drives"
    __table_args__ = (
        db.Index("ix_drives_status_deadline", "status", "application_deadline"),
        db.Index("ix_drives_company_status", "company_id", "status"),
    )

    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(
        db.Integer,
        db.ForeignKey("companies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    job_role = db.Column(db.String(150), nullable=False)
    package_lpa = db.Column(db.Numeric(6, 2), nullable=True)
    location = db.Column(db.String(150), nullable=True)
    job_description = db.Column(db.Text, nullable=True)
    openings = db.Column(db.Integer, nullable=True)
    status = db.Column(
        db.Enum(
            DriveStatus,
            native_enum=False,
            length=20,
            values_callable=lambda enum_cls: [m.value for m in enum_cls],
            validate_strings=True,
        ),
        nullable=False,
        default=DriveStatus.DRAFT,
        index=True,
    )
    application_open_date = db.Column(db.Date, nullable=False, default=date.today)
    application_deadline = db.Column(db.Date, nullable=False)
    created_by_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    company = db.relationship("Company", back_populates="drives")
    created_by = db.relationship(
        "User", back_populates="created_drives", foreign_keys=[created_by_id]
    )
    eligibility = db.relationship(
        "EligibilityCriteria",
        back_populates="drive",
        uselist=False,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    branches = db.relationship(
        "EligibleBranch",
        back_populates="drive",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="selectin",
    )
    required_skills = db.relationship(
        "RequiredSkill",
        back_populates="drive",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="selectin",
    )
    applications = db.relationship(
        "Application",
        back_populates="drive",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    # ------------------------------------------------------------- helpers
    @property
    def status_label(self) -> str:
        return self.status.value

    @property
    def branch_names(self) -> list[str]:
        return sorted(b.branch for b in self.branches)

    @property
    def required_skill_names(self) -> list[str]:
        return sorted(s.skill_name for s in self.required_skills)

    @property
    def is_open(self) -> bool:
        today = date.today()
        return (
            self.status == DriveStatus.PUBLISHED
            and self.application_open_date <= today <= self.application_deadline
        )

    @property
    def days_left(self) -> int:
        return (self.application_deadline - date.today()).days

    @property
    def is_expired(self) -> bool:
        return date.today() > self.application_deadline

    @property
    def package_label(self) -> str:
        if self.package_lpa is None:
            return "Not disclosed"
        return f"₹{self.package_lpa:g} LPA"

    def __repr__(self) -> str:  # pragma: no cover
        return f"<PlacementDrive {self.company.name if self.company else ''} - {self.job_role}>"


class EligibilityCriteria(TimestampMixin, db.Model):
    __tablename__ = "eligibility_criteria"

    id = db.Column(db.Integer, primary_key=True)
    drive_id = db.Column(
        db.Integer,
        db.ForeignKey("placement_drives.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    min_cgpa = db.Column(db.Numeric(4, 2), nullable=True)
    max_active_backlogs = db.Column(db.Integer, nullable=True)
    max_previous_backlogs = db.Column(db.Integer, nullable=True)
    min_tenth_percentage = db.Column(db.Numeric(5, 2), nullable=True)
    min_twelfth_percentage = db.Column(db.Numeric(5, 2), nullable=True)
    graduation_year = db.Column(db.Integer, nullable=True)

    drive = db.relationship("PlacementDrive", back_populates="eligibility")


class EligibleBranch(db.Model):
    __tablename__ = "eligible_branches"
    __table_args__ = (
        db.UniqueConstraint("drive_id", "branch", name="uq_drive_branch"),
        db.Index("ix_eligible_branches_branch", "branch"),
    )

    id = db.Column(db.Integer, primary_key=True)
    drive_id = db.Column(
        db.Integer,
        db.ForeignKey("placement_drives.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    branch = db.Column(db.String(20), nullable=False)

    drive = db.relationship("PlacementDrive", back_populates="branches")


class RequiredSkill(db.Model):
    __tablename__ = "required_skills"
    __table_args__ = (
        db.UniqueConstraint("drive_id", "skill_name", name="uq_drive_skill"),
    )

    id = db.Column(db.Integer, primary_key=True)
    drive_id = db.Column(
        db.Integer,
        db.ForeignKey("placement_drives.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    skill_name = db.Column(db.String(80), nullable=False)

    drive = db.relationship("PlacementDrive", back_populates="required_skills")
