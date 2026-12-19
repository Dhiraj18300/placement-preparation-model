"""Aptitude test, attempt and answer models."""
from datetime import datetime, timezone

from app.extensions import db
from app.models.base import TimestampMixin, utcnow

ATTEMPT_IN_PROGRESS = "In Progress"
ATTEMPT_COMPLETED = "Completed"
ATTEMPT_EXPIRED = "Expired"


class Test(TimestampMixin, db.Model):
    __test__ = False
    __tablename__ = "tests"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(180), nullable=False)
    category = db.Column(db.String(50), nullable=False, index=True)
    description = db.Column(db.Text, nullable=True)
    duration_minutes = db.Column(db.Integer, nullable=False, default=15)
    is_active = db.Column(db.Boolean, nullable=False, default=True, index=True)
    created_by_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    created_by = db.relationship("User", foreign_keys=[created_by_id])
    questions = db.relationship(
        "TestQuestion",
        back_populates="test",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="TestQuestion.id",
    )
    attempts = db.relationship(
        "TestAttempt",
        back_populates="test",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    @property
    def question_count(self) -> int:
        return len(self.questions)

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Test {self.id} {self.title}>"


class TestQuestion(db.Model):
    __tablename__ = "test_questions"
    __table_args__ = (
        db.UniqueConstraint("test_id", "question_id", name="uq_test_question"),
    )

    id = db.Column(db.Integer, primary_key=True)
    test_id = db.Column(
        db.Integer,
        db.ForeignKey("tests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    question_id = db.Column(
        db.Integer,
        db.ForeignKey("questions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    test = db.relationship("Test", back_populates="questions")
    question = db.relationship("AptitudeQuestion")


class TestAttempt(db.Model):
    __test__ = False
    __tablename__ = "test_attempts"
    __table_args__ = (
        db.Index("ix_attempts_student_status", "student_id", "status"),
        db.Index("ix_attempts_test_submitted", "test_id", "submitted_at"),
    )

    id = db.Column(db.Integer, primary_key=True)
    test_id = db.Column(
        db.Integer,
        db.ForeignKey("tests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    student_id = db.Column(
        db.Integer,
        db.ForeignKey("student_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    started_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    expires_at = db.Column(db.DateTime, nullable=False)
    submitted_at = db.Column(db.DateTime, nullable=True)
    score = db.Column(db.Integer, nullable=False, default=0)
    total_questions = db.Column(db.Integer, nullable=False, default=0)
    percentage = db.Column(db.Numeric(5, 2), nullable=True)
    status = db.Column(
        db.String(20), nullable=False, default=ATTEMPT_IN_PROGRESS, index=True
    )

    test = db.relationship("Test", back_populates="attempts")
    student = db.relationship("StudentProfile", back_populates="test_attempts")
    answers = db.relationship(
        "StudentAnswer",
        back_populates="attempt",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    @property
    def is_completed(self) -> bool:
        return self.status in {ATTEMPT_COMPLETED, ATTEMPT_EXPIRED}

    @property
    def remaining_seconds(self) -> int:
        if self.expires_at is None:
            return 0
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        return max(0, int((self.expires_at - now).total_seconds()))

    @property
    def is_time_expired(self) -> bool:
        return self.remaining_seconds <= 0

    @property
    def percentage_value(self) -> float:
        return float(self.percentage) if self.percentage is not None else 0.0

    def __repr__(self) -> str:  # pragma: no cover
        return f"<TestAttempt {self.id} {self.status}>"


class StudentAnswer(db.Model):
    __tablename__ = "student_answers"
    __table_args__ = (
        db.UniqueConstraint("attempt_id", "question_id", name="uq_attempt_question"),
    )

    id = db.Column(db.Integer, primary_key=True)
    attempt_id = db.Column(
        db.Integer,
        db.ForeignKey("test_attempts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    question_id = db.Column(
        db.Integer,
        db.ForeignKey("questions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    selected_option = db.Column(db.String(1), nullable=True)
    is_correct = db.Column(db.Boolean, nullable=False, default=False)
    answered_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    attempt = db.relationship("TestAttempt", back_populates="answers")
    question = db.relationship("AptitudeQuestion")
