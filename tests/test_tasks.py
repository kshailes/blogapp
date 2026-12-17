import smtplib
import socket

from kombu.exceptions import OperationalError

from app import tasks
from app.models import User
from app.tasks import build_welcome_email, send_welcome_email


def register(client, email="new@x.com"):
    return client.post(
        "/v1/auth/register",
        json={"name": "Asha", "email": email, "password": "12345678"},
    )


def test_register_queues_welcome_email_with_user_id(client, queued_emails):
    response = register(client)

    assert response.status_code == 201
    assert queued_emails == [(response.json()["id"],)]  # an id, not the User object


def test_failed_register_queues_nothing(client, queued_emails):
    register(client)
    queued_emails.clear()

    assert register(client).status_code == 409  # same email again
    assert queued_emails == []


def test_queue_down_still_registers(client, monkeypatch):
    def broken_delay(*args):
        raise OperationalError("broker unreachable")

    monkeypatch.setattr(send_welcome_email, "delay", broken_delay)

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


def test_smtp_errors_are_retried_but_bugs_are_not():
    retry_on = send_welcome_email.autoretry_for
    assert issubclass(smtplib.SMTPServerDisconnected, retry_on)
    assert issubclass(ConnectionRefusedError, retry_on)
    assert issubclass(socket.gaierror, retry_on)  # mail host name not found
    assert issubclass(TimeoutError, retry_on)
    assert not issubclass(KeyError, retry_on)  # a code bug: retrying won't fix it


def test_task_sends_email(monkeypatch):
    sent = []
    monkeypatch.setattr(
        tasks, "build_welcome_email", lambda db, uid: ("a@x.com", "S", "B")
    )
    monkeypatch.setattr(tasks, "send_email", lambda *email: sent.append(email))

    send_welcome_email.run(1)  # .run() = call the function directly, no queue

    assert sent == [("a@x.com", "S", "B")]


def test_task_skips_deleted_user(monkeypatch):
    sent = []
    monkeypatch.setattr(tasks, "build_welcome_email", lambda db, uid: None)
    monkeypatch.setattr(tasks, "send_email", lambda *email: sent.append(email))

    send_welcome_email.run(1)

    assert sent == []
