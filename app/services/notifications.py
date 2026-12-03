"""In-app notification helpers."""
from datetime import date, timedelta

from app.extensions import db
from app.models import Notification, User
from app.models.base import utcnow
from app.constants import Role


def create_notification(
    user: User,
    title: str,
    message: str,
    category: str = "Announcement",
    link: str | None = None,
) -> Notification:
    notification = Notification(
        user_id=user.id,
        title=title[:200],
        message=message,
        category=category,
        link=link,
    )
    db.session.add(notification)
    return notification


def notify_users(
    users,
    title: str,
    message: str,
    category: str = "Announcement",
    link: str | None = None,
) -> int:
    count = 0
    for user in users:
        create_notification(user, title, message, category, link)
        count += 1
    return count


def notify_students(
    title: str,
    message: str,
    category: str = "Announcement",
    link: str | None = None,
) -> int:
    students = (
        User.query.filter_by(role=Role.STUDENT, is_active=True)
        .order_by(User.id)
        .all()
    )
    return notify_users(students, title, message, category, link)


def notify_drive_published(drive) -> int:
    from app.services.eligibility import evaluate_drive

    students = User.query.filter_by(role=Role.STUDENT, is_active=True).all()
    count = 0
    for user in students:
        if not user.profile:
            continue
        result = evaluate_drive(drive, user.profile)
        if result.eligible:
            create_notification(
                user,
                f"New placement drive: {drive.company.name}",
                (
                    f"{drive.company.name} is hiring for the role of {drive.job_role} "
                    f"at {drive.package_label}. Apply before "
                    f"{drive.application_deadline.strftime('%d %b %Y')}."
                ),
                "Placement Drive",
                link=f"/placements/{drive.id}",
            )
            count += 1
    return count


def notify_application_status(application, remarks: str | None = None) -> None:
    student_user = application.student.user
    title = f"Application update: {application.drive.company.name}"
    message = (
        f"Your application for {application.drive.job_role} is now "
        f"\"{application.status.value}\"."
    )
    if remarks:
        message += f" Note: {remarks}"
    create_notification(
        student_user,
        title,
        message,
        "Application",
        link=f"/student/applications/{application.id}",
    )


def notify_new_test(test) -> int:
    return notify_students(
        f"New aptitude test: {test.title}",
        (
            f"A new {test.category} test with {test.question_count} questions "
            f"({test.duration_minutes} minutes) is available in Aptitude Practice."
        ),
        "Aptitude Test",
        link="/aptitude",
    )


def notify_new_coding_question(question) -> int:
    return notify_students(
        f"New coding practice: {question.title}",
        (
            f"A new {question.difficulty} {question.topic} problem has been added "
            "to the coding practice section."
        ),
        "Coding Practice",
        link=f"/coding/{question.id}",
    )


def send_deadline_reminders(days: int = 3) -> int:
    """Create one reminder per eligible student/drive pair for drives closing soon."""
    from app.constants import DriveStatus
    from app.models import PlacementDrive
    from app.services.eligibility import evaluate_drive

    today = date.today()
    drives = (
        PlacementDrive.query.filter(
            PlacementDrive.status == DriveStatus.PUBLISHED,
            PlacementDrive.application_deadline >= today,
            PlacementDrive.application_deadline <= today + timedelta(days=days),
        )
        .order_by(PlacementDrive.application_deadline.asc())
        .all()
    )
    created = 0
    for drive in drives:
        link = f"/placements/{drive.id}"
        students = User.query.filter_by(role=Role.STUDENT, is_active=True).all()
        for user in students:
            if not user.profile:
                continue
            if not evaluate_drive(drive, user.profile).eligible:
                continue
            if drive.applications and any(
                app.student_id == user.profile.id for app in drive.applications
            ):
                continue
            exists = Notification.query.filter_by(
                user_id=user.id, category="Deadline", link=link
            ).first()
            if exists:
                continue
            create_notification(
                user,
                f"Deadline approaching: {drive.company.name}",
                (
                    f"Applications for {drive.job_role} close on "
                    f"{drive.application_deadline.strftime('%d %b %Y')}. "
                    "Complete your application soon."
                ),
                "Deadline",
                link=link,
            )
            created += 1
    db.session.commit()
    return created


def mark_read(notification: Notification) -> None:
    if not notification.is_read:
        notification.is_read = True
        notification.read_at = utcnow()


def mark_all_read(user_id: int) -> int:
    updated = (
        Notification.query.filter_by(user_id=user_id, is_read=False)
        .update({"is_read": True, "read_at": utcnow()}, synchronize_session=False)
    )
    db.session.commit()
    return updated
