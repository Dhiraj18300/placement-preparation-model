"""Job application and status-history models."""
from app.constants import ApplicationStatus
from app.extensions import db
from app.models.base import TimestampMixin, utcnow


def application_status_type():
    return db.Enum(
        ApplicationStatus,
        native_enum=False,
        length=30,
        values_callable=lambda enum_cls: [m.value for m in enum_cls],
        validate_strings=True,
    )


class Application(TimestampMixin, db.Model):
    __tablename__ = "applications"
    __table_args__ = (
        db.UniqueConstraint("drive_id", "student_id", name="uq_drive_student_application"),
        db.Index("ix_applications_status_updated", "status", "updated_at"),
    )

    id = db.Column(db.Integer, primary_key=True)
    drive_id = db.Column(
        db.Integer,
        db.ForeignKey("placement_drives.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    student_id = db.Column(
        db.Integer,
        db.ForeignKey("student_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status = db.Column(
        application_status_type(), nullable=False, default=ApplicationStatus.APPLIED
    )
    applied_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    status_updated_at = db.Column(
        db.DateTime, default=utcnow, onupdate=utcnow, nullable=False
    )
    updated_by_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    drive = db.relationship("PlacementDrive", back_populates="applications")
    student = db.relationship("StudentProfile", back_populates="applications")
    updated_by = db.relationship("User", foreign_keys=[updated_by_id])
    history = db.relationship(
        "ApplicationStatusHistory",
        back_populates="application",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ApplicationStatusHistory.changed_at",
    )

    @property
    def status_label(self) -> str:
        return self.status.value

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Application {self.id} {self.status.value}>"


class ApplicationStatusHistory(db.Model):
    __tablename__ = "application_status_history"
    __table_args__ = (
        db.Index("ix_status_history_application_time", "application_id", "changed_at"),
    )

    id = db.Column(db.Integer, primary_key=True)
    application_id = db.Column(
        db.Integer,
        db.ForeignKey("applications.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status = db.Column(application_status_type(), nullable=False)
    remarks = db.Column(db.String(500), nullable=True)
    changed_by_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    changed_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    application = db.relationship("Application", back_populates="history")
    changed_by = db.relationship("User", foreign_keys=[changed_by_id])
