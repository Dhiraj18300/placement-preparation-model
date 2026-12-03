"""Aptitude question and coding practice models."""
from app.extensions import db
from app.models.base import TimestampMixin, utcnow


class AptitudeQuestion(TimestampMixin, db.Model):
    __tablename__ = "questions"
    __table_args__ = (
        db.Index("ix_questions_category_active", "category", "is_active"),
        db.CheckConstraint(
            "correct_option IN ('A', 'B', 'C', 'D')",
            name="ck_question_correct_option",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    category = db.Column(db.String(50), nullable=False, index=True)
    question_text = db.Column(db.Text, nullable=False)
    option_a = db.Column(db.String(500), nullable=False)
    option_b = db.Column(db.String(500), nullable=False)
    option_c = db.Column(db.String(500), nullable=False)
    option_d = db.Column(db.String(500), nullable=False)
    correct_option = db.Column(db.String(1), nullable=False)
    explanation = db.Column(db.Text, nullable=True)
    difficulty = db.Column(db.String(10), nullable=False, default="Easy")
    is_active = db.Column(db.Boolean, nullable=False, default=True, index=True)
    created_by_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    created_by = db.relationship("User", foreign_keys=[created_by_id])

    @property
    def options(self) -> dict[str, str]:
        return {
            "A": self.option_a,
            "B": self.option_b,
            "C": self.option_c,
            "D": self.option_d,
        }

    @property
    def correct_answer_text(self) -> str:
        return self.options.get(self.correct_option, "")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<AptitudeQuestion {self.id} {self.category}>"


class CodingQuestion(TimestampMixin, db.Model):
    __tablename__ = "coding_questions"
    __table_args__ = (
        db.Index("ix_coding_difficulty_topic", "difficulty", "topic"),
    )

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(180), nullable=False)
    description = db.Column(db.Text, nullable=False)
    input_format = db.Column(db.Text, nullable=True)
    output_format = db.Column(db.Text, nullable=True)
    sample_input = db.Column(db.Text, nullable=True)
    sample_output = db.Column(db.Text, nullable=True)
    difficulty = db.Column(db.String(10), nullable=False, default="Easy", index=True)
    topic = db.Column(db.String(60), nullable=False, index=True)
    practice_url = db.Column(db.String(500), nullable=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True, index=True)
    created_by_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    created_by = db.relationship("User", foreign_keys=[created_by_id])
    bookmarks = db.relationship(
        "BookmarkedQuestion",
        back_populates="question",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    completions = db.relationship(
        "CompletedCodingQuestion",
        back_populates="question",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<CodingQuestion {self.id} {self.title}>"


class BookmarkedQuestion(db.Model):
    __tablename__ = "bookmarked_questions"
    __table_args__ = (
        db.UniqueConstraint(
            "user_id", "coding_question_id", name="uq_coding_bookmark"
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    coding_question_id = db.Column(
        db.Integer,
        db.ForeignKey("coding_questions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    question = db.relationship("CodingQuestion", back_populates="bookmarks")


class CompletedCodingQuestion(db.Model):
    __tablename__ = "completed_coding_questions"
    __table_args__ = (
        db.UniqueConstraint(
            "user_id", "coding_question_id", name="uq_coding_completion"
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    coding_question_id = db.Column(
        db.Integer,
        db.ForeignKey("coding_questions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    completed_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    question = db.relationship("CodingQuestion", back_populates="completions")
