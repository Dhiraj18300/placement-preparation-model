"""Coding practice catalogue with bookmarks and completion tracking."""
from flask import (
    Blueprint,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user
from sqlalchemy import or_

from app.coding import bp
from app.constants import CODING_TOPICS, DIFFICULTIES
from app.decorators import student_required
from app.extensions import db
from app.models import (
    BookmarkedQuestion,
    CodingQuestion,
    CompletedCodingQuestion,
)
from app.services.readiness import coding_topic_progress
from app.utils import safe_redirect_target


@bp.get("/")
@student_required
def index():
    search = request.args.get("q", "").strip()
    difficulty = request.args.get("difficulty", "").strip()
    topic = request.args.get("topic", "").strip()
    status = request.args.get("status", "").strip()
    page = request.args.get("page", 1, type=int)

    bookmarked_ids = {
        row.coding_question_id
        for row in BookmarkedQuestion.query.filter_by(user_id=current_user.id).all()
    }
    completed_ids = {
        row.coding_question_id
        for row in CompletedCodingQuestion.query.filter_by(
            user_id=current_user.id
        ).all()
    }

    query = CodingQuestion.query.filter_by(is_active=True)
    if search:
        like = f"%{search}%"
        query = query.filter(
            or_(
                CodingQuestion.title.ilike(like),
                CodingQuestion.description.ilike(like),
                CodingQuestion.topic.ilike(like),
            )
        )
    if difficulty:
        query = query.filter(CodingQuestion.difficulty == difficulty)
    if topic:
        query = query.filter(CodingQuestion.topic == topic)
    if status == "completed":
        query = query.filter(CodingQuestion.id.in_(completed_ids or {-1}))
    elif status == "bookmarked":
        query = query.filter(CodingQuestion.id.in_(bookmarked_ids or {-1}))
    elif status == "pending":
        query = query.filter(~CodingQuestion.id.in_(completed_ids or {-1}))

    pagination = query.order_by(CodingQuestion.difficulty.asc(), CodingQuestion.id).paginate(
        page=page,
        per_page=current_app.config["ITEMS_PER_PAGE"],
        error_out=False,
    )
    progress = coding_topic_progress(current_user.profile)
    total_active = CodingQuestion.query.filter_by(is_active=True).count()
    return render_template(
        "coding/index.html",
        pagination=pagination,
        questions=pagination.items,
        bookmarked_ids=bookmarked_ids,
        completed_ids=completed_ids,
        search=search,
        difficulty=difficulty,
        topic=topic,
        status=status,
        difficulties=DIFFICULTIES,
        topics=CODING_TOPICS,
        progress=progress,
        total_active=total_active,
        completed_count=len(completed_ids),
        bookmarked_count=len(bookmarked_ids),
    )


@bp.get("/<int:question_id>")
@student_required
def detail(question_id):
    question = CodingQuestion.query.filter_by(
        id=question_id, is_active=True
    ).first_or_404()
    is_bookmarked = (
        BookmarkedQuestion.query.filter_by(
            user_id=current_user.id, coding_question_id=question.id
        ).first()
        is not None
    )
    is_completed = (
        CompletedCodingQuestion.query.filter_by(
            user_id=current_user.id, coding_question_id=question.id
        ).first()
        is not None
    )
    return render_template(
        "coding/detail.html",
        question=question,
        is_bookmarked=is_bookmarked,
        is_completed=is_completed,
    )


@bp.post("/<int:question_id>/bookmark")
@student_required
def toggle_bookmark(question_id):
    question = CodingQuestion.query.filter_by(
        id=question_id, is_active=True
    ).first_or_404()
    existing = BookmarkedQuestion.query.filter_by(
        user_id=current_user.id, coding_question_id=question.id
    ).first()
    if existing:
        db.session.delete(existing)
        message = "Bookmark removed."
    else:
        db.session.add(
            BookmarkedQuestion(
                user_id=current_user.id, coding_question_id=question.id
            )
        )
        message = "Question bookmarked for later."
    db.session.commit()
    flash(message, "success")
    return redirect(
        safe_redirect_target(
            request.form.get("next"), url_for("coding.detail", question_id=question.id)
        )
    )


@bp.post("/<int:question_id>/complete")
@student_required
def toggle_complete(question_id):
    question = CodingQuestion.query.filter_by(
        id=question_id, is_active=True
    ).first_or_404()
    existing = CompletedCodingQuestion.query.filter_by(
        user_id=current_user.id, coding_question_id=question.id
    ).first()
    if existing:
        db.session.delete(existing)
        message = "Question marked as not completed."
    else:
        db.session.add(
            CompletedCodingQuestion(
                user_id=current_user.id, coding_question_id=question.id
            )
        )
        message = "Question marked as completed. Keep going!"
    db.session.commit()
    flash(message, "success")
    return redirect(
        safe_redirect_target(
            request.form.get("next"), url_for("coding.detail", question_id=question.id)
        )
    )
