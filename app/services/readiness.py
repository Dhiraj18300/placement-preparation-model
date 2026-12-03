"""Placement readiness analytics.

Readiness = Aptitude*0.25 + Logical*0.20 + Technical*0.25 + Coding*0.30.
A score is only labelled "complete" when all four components have data;
otherwise the UI shows an incomplete-data message rather than a misleading
number.
"""
from collections import defaultdict

from sqlalchemy import func

from app.constants import APTITUDE_CATEGORIES
from app.extensions import db
from app.models import (
    BookmarkedQuestion,
    CodingQuestion,
    CompletedCodingQuestion,
    StudentProfile,
    Test,
    TestAttempt,
)
from app.models.test import ATTEMPT_COMPLETED

READINESS_WEIGHTS = {
    "aptitude": 0.25,
    "logical": 0.20,
    "technical": 0.25,
    "coding": 0.30,
}

CATEGORY_META = {
    "aptitude": {
        "label": "Aptitude",
        "test_category": "Quantitative Aptitude",
        "icon": "bi-calculator",
        "color": "#2563eb",
        "suggestions": [
            "Percentages, profit & loss and time-speed-distance",
            "Permutations, combinations and probability",
            "Timed sectional mocks to improve speed",
        ],
    },
    "logical": {
        "label": "Logical Reasoning",
        "test_category": "Logical Reasoning",
        "icon": "bi-diagram-3",
        "color": "#7c3aed",
        "suggestions": [
            "Series and coding-decoding puzzles",
            "Blood relations and seating arrangements",
            "Syllogism and statement-conclusion questions",
        ],
    },
    "technical": {
        "label": "Technical Knowledge",
        "test_category": "Technical MCQ",
        "icon": "bi-cpu",
        "color": "#0d9488",
        "suggestions": [
            "DBMS: normalization, SQL joins and transactions",
            "Operating systems and computer networks fundamentals",
            "OOP concepts and data structures revision",
        ],
    },
    "coding": {
        "label": "Coding",
        "test_category": None,
        "icon": "bi-code-slash",
        "color": "#ea580c",
        "suggestions": [
            "Array and string manipulation problems",
            "Searching, sorting and two-pointer patterns",
            "Dynamic programming and recursion practice",
        ],
    },
}


def _avg_for_category(student_id: int, category: str) -> tuple[float | None, int]:
    row = (
        db.session.query(
            func.avg(TestAttempt.percentage),
            func.count(TestAttempt.id),
        )
        .join(Test, TestAttempt.test_id == Test.id)
        .filter(
            TestAttempt.student_id == student_id,
            TestAttempt.status == ATTEMPT_COMPLETED,
            Test.category == category,
        )
        .one()
    )
    avg, count = row
    return (round(float(avg), 1) if avg is not None else None, int(count or 0))


def get_readiness(student: StudentProfile) -> dict:
    scores: dict[str, float | None] = {}
    attempt_counts: dict[str, int] = {}
    test_totals: dict[str, int] = {}

    for key in ("aptitude", "logical", "technical"):
        meta = CATEGORY_META[key]
        avg, count = _avg_for_category(student.id, meta["test_category"])
        scores[key] = avg
        attempt_counts[key] = count
        test_totals[key] = 0

    # Coding score = completion percentage of the active coding question bank.
    total_coding = (
        db.session.query(func.count(CodingQuestion.id))
        .filter(CodingQuestion.is_active.is_(True))
        .scalar()
        or 0
    )
    completed_coding = (
        db.session.query(func.count(CompletedCodingQuestion.id))
        .filter(
            CompletedCodingQuestion.user_id == student.user_id,
            CompletedCodingQuestion.coding_question_id == CodingQuestion.id,
            CodingQuestion.is_active.is_(True),
        )
        .scalar()
        or 0
    )
    scores["coding"] = (
        round(completed_coding * 100 / total_coding, 1) if total_coding else None
    )
    attempt_counts["coding"] = completed_coding
    test_totals["coding"] = total_coding

    components = []
    for key, weight in READINESS_WEIGHTS.items():
        meta = CATEGORY_META[key]
        components.append(
            {
                "key": key,
                "label": meta["label"],
                "icon": meta["icon"],
                "color": meta["color"],
                "weight": int(weight * 100),
                "score": scores[key],
                "count": attempt_counts[key],
                "total": test_totals[key],
                "has_data": (
                    scores[key] is not None
                    and (
                        attempt_counts[key] > 0
                        if key != "coding"
                        else completed_coding > 0 and total_coding > 0
                    )
                ),
                "suggestions": meta["suggestions"],
            }
        )

    readability_ready = all(component["has_data"] for component in components)
    overall = None
    if readability_ready:
        overall = round(
            sum(
                (component["score"] or 0) * READINESS_WEIGHTS[component["key"]]
                for component in components
            ),
            1,
        )

    available = [c for c in components if c["has_data"]]
    strongest = max(available, key=lambda c: c["score"] or 0) if available else None
    weakest = min(available, key=lambda c: c["score"] or 0) if available else None

    suggestions = []
    if weakest:
        suggestions = list(CATEGORY_META[weakest["key"]]["suggestions"])
    else:
        suggestions = [
            "Attempt at least one aptitude test in each category",
            "Solve and mark coding questions as completed",
            "Upload your resume and complete your profile",
        ]

    missing_components = [c["label"] for c in components if not c["has_data"]]
    trend = _performance_trend(student.id)

    return {
        "complete": readability_ready,
        "overall": overall,
        "components": components,
        "strongest": strongest,
        "weakest": weakest,
        "suggestions": suggestions,
        "missing_components": missing_components,
        "trend": trend,
        "attempt_total": sum(
            attempt_counts[k] for k in ("aptitude", "logical", "technical")
        ),
        "coding": {
            "completed": completed_coding,
            "total": total_coding,
            "bookmarked": (
                db.session.query(func.count(BookmarkedQuestion.id))
                .filter(BookmarkedQuestion.user_id == student.user_id)
                .scalar()
                or 0
            ),
        },
    }


def _performance_trend(student_id: int) -> list[dict]:
    attempts = (
        TestAttempt.query.filter_by(
            student_id=student_id, status=ATTEMPT_COMPLETED
        )
        .order_by(TestAttempt.submitted_at.asc())
        .all()
    )
    points = []
    for attempt in attempts[-15:]:
        if not attempt.submitted_at:
            continue
        points.append(
            {
                "label": attempt.submitted_at.strftime("%d %b"),
                "score": attempt.percentage_value,
                "test": attempt.test.title,
                "category": attempt.test.category,
            }
        )
    return points


def category_performance(student: StudentProfile) -> list[dict]:
    """Averages by every aptitude category (including Verbal for practice stats)."""
    data = []
    for category in APTITUDE_CATEGORIES:
        avg, count = _avg_for_category(student.id, category)
        data.append(
            {
                "category": category,
                "average": avg,
                "attempts": count,
            }
        )
    return data


def test_statistics(student: StudentProfile) -> dict:
    completed = TestAttempt.query.filter_by(
        student_id=student.id, status=ATTEMPT_COMPLETED
    )
    total_attempts = completed.count()
    avg = completed.with_entities(func.avg(TestAttempt.percentage)).scalar()
    best = completed.with_entities(func.max(TestAttempt.percentage)).scalar()
    return {
        "attempts": total_attempts,
        "average": round(float(avg), 1) if avg is not None else 0,
        "best": round(float(best), 1) if best is not None else 0,
    }


def coding_topic_progress(student: StudentProfile) -> dict:
    """Completion counts grouped by coding topic for analytics tables."""
    totals = dict(
        db.session.query(CodingQuestion.topic, func.count(CodingQuestion.id))
        .filter(CodingQuestion.is_active.is_(True))
        .group_by(CodingQuestion.topic)
        .all()
    )
    completed = dict(
        db.session.query(CodingQuestion.topic, func.count(CompletedCodingQuestion.id))
        .join(
            CompletedCodingQuestion,
            CompletedCodingQuestion.coding_question_id == CodingQuestion.id,
        )
        .filter(
            CompletedCodingQuestion.user_id == student.user_id,
            CodingQuestion.is_active.is_(True),
        )
        .group_by(CodingQuestion.topic)
        .all()
    )
    topics = []
    for topic in sorted(totals):
        topics.append(
            {
                "topic": topic,
                "total": totals[topic],
                "completed": completed.get(topic, 0),
            }
        )
    return {"topics": topics}
