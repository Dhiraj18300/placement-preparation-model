"""User account model and role enum."""
from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app.constants import Role
from app.extensions import db
from app.models.base import TimestampMixin


def role_enum_type():
    return db.Enum(
        Role,
        native_enum=False,
        length=20,
        values_callable=lambda enum_cls: [member.value for member in enum_cls],
        validate_strings=True,
    )


class User(UserMixin, TimestampMixin, db.Model):
    __tablename__ = "users"
    __table_args__ = (db.Index("ix_users_role_active", "role", "is_active"),)

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(255), nullable=False, unique=True, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(role_enum_type(), nullable=False, default=Role.STUDENT)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    last_login_at = db.Column(db.DateTime, nullable=True)

    profile = db.relationship(
        "StudentProfile",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    notifications = db.relationship(
        "Notification",
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    created_drives = db.relationship(
        "PlacementDrive",
        back_populates="created_by",
        foreign_keys="PlacementDrive.created_by_id",
    )

    # ------------------------------------------------------------------ auth
    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return bool(self.password_hash) and check_password_hash(
            self.password_hash, password
        )

    # -------------------------------------------------------------- helpers
    @property
    def role_label(self) -> str:
        return self.role.value.replace("_", " ").title()

    def has_role(self, *roles: Role) -> bool:
        return self.role in roles

    def __repr__(self) -> str:  # pragma: no cover - debugging helper
        return f"<User {self.email} ({self.role.value})>"
