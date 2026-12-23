from datetime import UTC, datetime, timedelta

from app.models import User
from app.tasks import delete_unverified
from app.worker import celery_app

NOW = datetime(2026, 12, 18, 3, 0, tzinfo=UTC)


def add_user(db, email, days_old, verified=False, role="user"):
    created = NOW - timedelta(days=days_old)
    user = User(
        name="T",
        email=email,
        hashed_password="x",
        role=role,
        created_at=created,
        email_verified_at=created if verified else None,
    )
    db.add(user)
    db.flush()
    return user.id


def remaining_emails(db):
    return sorted(u.email for u in db.query(User).all())


def test_deletes_only_old_unverified_users(db):
    add_user(db, "old-unverified@x.com", days_old=8)
    add_user(db, "new-unverified@x.com", days_old=6)
    add_user(db, "old-verified@x.com", days_old=30, verified=True)

    assert delete_unverified(db, NOW) == 1
    assert remaining_emails(db) == ["new-unverified@x.com", "old-verified@x.com"]


def test_never_deletes_admins(db):
    add_user(db, "admin@x.com", days_old=30, role="admin")

    assert delete_unverified(db, NOW) == 0


def test_second_run_deletes_nothing(db):
    # Idempotent: if beat runs it twice (or two beats run), nothing breaks.
    add_user(db, "old@x.com", days_old=8)

    assert delete_unverified(db, NOW) == 1
    assert delete_unverified(db, NOW) == 0


def test_deletes_in_batches(db):
    for i in range(5):
        add_user(db, f"old{i}@x.com", days_old=8)

    assert delete_unverified(db, NOW, batch_size=2) == 5  # 2 + 2 + 1
    assert remaining_emails(db) == []


def test_exactly_seven_days_old_is_kept(db):
    # created_at < cutoff, not <=: the boundary user still has their full 7 days.
    add_user(db, "edge@x.com", days_old=7)

    assert delete_unverified(db, NOW) == 0


def test_cleanup_is_scheduled_daily():
    entry = celery_app.conf.beat_schedule["delete-unverified-users"]

    assert entry["task"] == "app.tasks.delete_unverified_users"
    assert entry["task"] in celery_app.tasks  # a real, registered task
    assert entry["schedule"].hour == {3}
    assert entry["schedule"].minute == {0}
