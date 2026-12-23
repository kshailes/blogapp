import smtplib
import socket

from kombu.exceptions import OperationalError

from app import tasks
from app.models import User
from app.tasks import (
    build_verification_email,
    build_welcome_email,
    send_verification_email,
    send_welcome_email,
)


def register(client, email="asha@x.com"):
    return client.post(
        "/v1/auth/register",
        json={"name": "Asha", "email": email, "password": "12345678"},
    )


def test_register_queues_verification_email_with_user_id(client, queued_emails):
    response = register(client)

    assert response.status_code == 201
    assert response.json()["email_verified_at"] is None
    assert queued_emails == [("send_verification_email", response.json()["id"])]


def test_register_conflict_queues_nothing(client, queued_emails):
    register(client)
    queued_emails.clear()

    assert register(client).status_code == 409  # same email again
    assert queued_emails == []


def test_register_still_works_when_queue_is_down(client, monkeypatch):
    def broker_down(*args):
        raise OperationalError("Error 111 connecting to queue:6379")

    monkeypatch.setattr(send_verification_email, "delay", broker_down)

    assert register(client).status_code == 201


def test_build_welcome_email(db):
    user = User(name="Asha", email="asha@x.com", hashed_password="x")
    db.add(user)
    db.flush()

    to, subject, body = build_welcome_email(db, user.id)

    assert to == "asha@x.com"
    assert subject == "Welcome to Blog"
    assert "Hi Asha" in body


def test_build_welcome_email_for_deleted_user(db):
    assert build_welcome_email(db, 999999) is None


def test_build_verification_email_has_link(db):
    user = User(name="Asha", email="asha@x.com", hashed_password="x")
    db.add(user)
    db.flush()

    to, subject, body = build_verification_email(db, user.id)

    assert to == "asha@x.com"
    assert subject == "Please verify your email"
    assert "/verify-email?token=" in body


def test_build_verification_email_skips_verified_user(db):
    # Idempotency at the job level: a re-run after verification sends nothing.
    user = User(name="Asha", email="asha@x.com", hashed_password="x")
    db.add(user)
    db.flush()
    user.email_verified_at = user.created_at
    db.flush()

    assert build_verification_email(db, user.id) is None


def test_network_errors_are_retried_but_bugs_are_not():
    for task in (send_welcome_email, send_verification_email):
        retry_on = task.autoretry_for
        assert issubclass(smtplib.SMTPServerDisconnected, retry_on)
        assert issubclass(ConnectionRefusedError, retry_on)
        assert issubclass(socket.gaierror, retry_on)  # mail host name not found
        assert issubclass(TimeoutError, retry_on)
        assert not issubclass(KeyError, retry_on)  # a code bug: retrying won't fix it


def test_retry_window_survives_a_long_outage():
    # Without jitter the waits would be 30, 60, 120, 240, 480, 600, 600, 600 s.
    for task in (send_welcome_email, send_verification_email):
        assert task.max_retries == 8
        assert task.retry_backoff == 30
        assert task.retry_backoff_max == 600


def test_task_sends_email(monkeypatch):
    sent = []
    monkeypatch.setattr(
        tasks, "build_welcome_email", lambda db, uid: ("a@x.com", "S", "B")
    )
    monkeypatch.setattr(tasks, "send_email", lambda *email: sent.append(email))

    send_welcome_email.run(1)  # .run() = call the function directly, no queue

    assert sent == [("a@x.com", "S", "B")]


def test_task_skips_when_nothing_to_send(monkeypatch):
    sent = []
    monkeypatch.setattr(tasks, "build_verification_email", lambda db, uid: None)
    monkeypatch.setattr(tasks, "send_email", lambda *email: sent.append(email))

    send_verification_email.run(1)

    assert sent == []
