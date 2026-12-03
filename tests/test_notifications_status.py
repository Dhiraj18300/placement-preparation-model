"""Application status history, notifications and deadline-reminder tests."""
from datetime import date, timedelta

from app.constants import ApplicationStatus, DriveStatus
from app.extensions import db
from app.models import (
    Application,
    ApplicationStatusHistory,
    Notification,
    PlacementDrive,
)
from app.services.notifications import send_deadline_reminders


def _apply(student_client, seed):
    response = student_client.post(f"/placements/{seed.open_drive.id}/apply")
    assert response.status_code == 302
    return Application.query.filter_by(
        drive_id=seed.open_drive.id, student_id=seed.student.id
    ).one()


def test_status_change_writes_history_and_notifies(student_client, tpo_client, seed):
    application = _apply(student_client, seed)
    response = tpo_client.post(
        f"/manage/applications/{application.id}",
        data={"status": ApplicationStatus.SHORTLISTED.value, "remarks": "Strong profile"},
        follow_redirects=False,
    )
    assert response.status_code == 302

    db.session.refresh(application)
    assert application.status == ApplicationStatus.SHORTLISTED
    assert application.updated_by_id == seed.tpo.id
    history = (
        ApplicationStatusHistory.query.filter_by(application_id=application.id)
        .order_by(ApplicationStatusHistory.id)
        .all()
    )
    assert len(history) == 2
    assert history[-1].status == ApplicationStatus.SHORTLISTED
    assert history[-1].remarks == "Strong profile"
    assert history[-1].changed_by_id == seed.tpo.id

    notification = Notification.query.filter_by(
        user_id=seed.student_user.id,
        category="Application",
        title="Application update: Acme Corp",
    ).one()
    assert "Shortlisted" in notification.message
    assert "Strong profile" in notification.message
    assert notification.link == f"/student/applications/{application.id}"


def test_unchanged_status_without_remarks_is_not_logged(student_client, tpo_client, seed):
    application = _apply(student_client, seed)
    response = tpo_client.post(
        f"/manage/applications/{application.id}",
        data={"status": ApplicationStatus.APPLIED.value, "remarks": ""},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"No status change" in response.data
    assert (
        ApplicationStatusHistory.query.filter_by(application_id=application.id).count()
        == 1
    )


def test_application_status_form_rejects_unknown_status(student_client, tpo_client, seed):
    application = _apply(student_client, seed)
    response = tpo_client.post(
        f"/manage/applications/{application.id}",
        data={"status": "NotAStatus", "remarks": "test"},
    )
    assert response.status_code == 200
    db.session.refresh(application)
    assert application.status == ApplicationStatus.APPLIED


def test_student_cannot_change_application_status(student_client, seed):
    application = _apply(student_client, seed)
    response = student_client.post(
        f"/manage/applications/{application.id}",
        data={"status": ApplicationStatus.SELECTED.value},
    )
    assert response.status_code == 302
    assert "portal=staff" in response.headers["Location"]
    db.session.refresh(application)
    assert application.status == ApplicationStatus.APPLIED


def test_notification_read_and_open_are_owner_scoped(
    app, student_client, other_student_client, seed
):
    notification = Notification(
        user_id=seed.student_user.id,
        title="Drive reminder",
        message="Apply soon.",
        category="Deadline",
        link="/placements",
    )
    db.session.add(notification)
    db.session.commit()

    assert (
        other_student_client.post(
            f"/student/notifications/{notification.id}/read"
        ).status_code
        == 404
    )
    assert (
        other_student_client.get(
            f"/student/notifications/{notification.id}/open"
        ).status_code
        == 404
    )

    response = student_client.post(f"/student/notifications/{notification.id}/read")
    assert response.status_code == 302
    db.session.refresh(notification)
    assert notification.is_read is True
    assert notification.read_at is not None

    notification.is_read = False
    notification.read_at = None
    db.session.commit()
    response = student_client.get(f"/student/notifications/{notification.id}/open")
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/placements")
    db.session.refresh(notification)
    assert notification.is_read is True


def test_mark_all_notifications_read(app, student_client, seed):
    for index in range(3):
        db.session.add(
            Notification(
                user_id=seed.student_user.id,
                title=f"Notice {index}",
                message="Body",
            )
        )
    db.session.add(
        Notification(user_id=seed.other_user.id, title="Other", message="Body")
    )
    db.session.commit()

    response = student_client.post(
        "/student/notifications/read-all", follow_redirects=True
    )
    assert response.status_code == 200
    assert Notification.query.filter_by(
        user_id=seed.student_user.id, is_read=False
    ).count() == 0
    assert Notification.query.filter_by(
        user_id=seed.other_user.id, is_read=False
    ).count() == 1


def test_staff_can_mark_own_notifications_read(tpo_client, seed):
    db.session.add(
        Notification(user_id=seed.tpo.id, title="Staff notice", message="Body")
    )
    db.session.add(
        Notification(user_id=seed.admin.id, title="Admin notice", message="Body")
    )
    db.session.commit()

    response = tpo_client.post(
        "/manage/notifications/mark-read", follow_redirects=True
    )
    assert response.status_code == 200
    assert (
        Notification.query.filter_by(
            user_id=seed.tpo.id, is_read=False
        ).count()
        == 0
    )
    assert (
        Notification.query.filter_by(
            user_id=seed.admin.id, is_read=False
        ).count()
        == 1
    )


def test_deadline_reminders_are_sent_once_to_eligible_students(app, seed):
    seed.open_drive.application_deadline = date.today() + timedelta(days=2)
    db.session.commit()

    created = send_deadline_reminders(days=3)
    assert created == 1
    reminder = Notification.query.filter_by(
        user_id=seed.student_user.id, category="Deadline"
    ).one()
    assert "Deadline approaching" in reminder.title
    assert Notification.query.filter_by(
        user_id=seed.other_user.id, category="Deadline"
    ).count() == 0

    assert send_deadline_reminders(days=3) == 0
    assert (
        Notification.query.filter_by(
            user_id=seed.student_user.id, category="Deadline"
        ).count()
        == 1
    )


def test_deadline_reminders_skip_students_who_already_applied(
    student_client, seed
):
    # Keep the test database session in sync with the request's committed apply.
    student_client.post(f"/placements/{seed.open_drive.id}/apply")
    seed.open_drive.application_deadline = date.today() + timedelta(days=2)
    db.session.commit()
    assert send_deadline_reminders(days=3) == 0


def test_publishing_draft_drive_notifies_only_eligible_students(tpo_client, seed):
    draft = seed.draft_drive
    response = tpo_client.post(
        f"/manage/drives/{draft.id}/status", data={"action": "publish"}
    )
    assert response.status_code == 302
    db.session.refresh(draft)
    assert draft.status == DriveStatus.PUBLISHED

    assert Notification.query.filter_by(
        user_id=seed.student_user.id,
        category="Placement Drive",
        link=f"/placements/{draft.id}",
    ).count() == 1
    assert Notification.query.filter_by(
        user_id=seed.other_user.id,
        category="Placement Drive",
        link=f"/placements/{draft.id}",
    ).count() == 0


def test_staff_broadcast_notification_reaches_students(tpo_client, seed):
    response = tpo_client.post(
        "/manage/notifications",
        data={
            "title": "Placement week",
            "message": "Several drives open this week.",
            "category": "Announcement",
            "audience": "students",
            "link": "/placements/",
        },
        follow_redirects=False,
    )
    assert response.status_code == 302
    for user in (seed.student_user, seed.other_user):
        assert Notification.query.filter_by(
            user_id=user.id, title="Placement week"
        ).count() == 1


def test_admin_broadcast_notification_reaches_everyone(admin_client, seed):
    response = admin_client.post(
        "/manage/notifications",
        data={
            "title": "System maintenance",
            "message": "The portal will be read-only tonight.",
            "category": "Announcement",
            "audience": "all",
            "link": "/",
        },
        follow_redirects=False,
    )
    assert response.status_code == 302
    for user in (
        seed.admin,
        seed.tpo,
        seed.student_user,
        seed.other_user,
    ):
        assert Notification.query.filter_by(
            user_id=user.id, title="System maintenance"
        ).count() == 1


def test_notification_link_must_be_local(tpo_client, seed):
    response = tpo_client.post(
        "/manage/notifications",
        data={
            "title": "Bad link",
            "message": "This should not be accepted.",
            "category": "Announcement",
            "audience": "students",
            "link": "https://evil.example",
        },
    )
    assert response.status_code == 200
    assert Notification.query.filter_by(title="Bad link").count() == 0


def test_only_admin_can_delete_notifications(tpo_client, admin_client, seed):
    notification = Notification(
        user_id=seed.student_user.id, title="Delete me", message="Body"
    )
    db.session.add(notification)
    db.session.commit()
    notification_id = notification.id

    assert (
        tpo_client.post(f"/manage/notifications/{notification_id}/delete").status_code
        == 403
    )
    assert db.session.get(Notification, notification_id) is not None

    response = admin_client.post(f"/manage/notifications/{notification_id}/delete")
    assert response.status_code == 302
    assert db.session.get(Notification, notification_id) is None
