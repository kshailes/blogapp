from datetime import UTC, datetime, timedelta

import jwt

from app.config import get_settings
from app.security import create_access_token, create_email_token


def register(client, email="asha@x.com"):
    response = client.post(
        "/v1/auth/register",
        json={"name": "Asha", "email": email, "password": "12345678"},
    )
    assert response.status_code == 201
    return response.json()["id"]


def verify(client, token):
    return client.post("/v1/auth/verify-email", json={"token": token})


def test_verify_sets_timestamp_and_queues_welcome(client, queued_emails):
    user_id = register(client)
    queued_emails.clear()

    response = verify(client, create_email_token(user_id))

    assert response.status_code == 200
    assert response.json()["email_verified_at"] is not None
    assert queued_emails == [("send_welcome_email", user_id)]


def test_second_click_is_safe(client, queued_emails):
    # Idempotency: same token twice -> same result, no second welcome email,
    # and the first timestamp is kept.
    user_id = register(client)
    token = create_email_token(user_id)
    first = verify(client, token).json()["email_verified_at"]
    queued_emails.clear()

    response = verify(client, token)

    assert response.status_code == 200
    assert response.json()["email_verified_at"] == first
    assert queued_emails == []


def test_bad_token_is_400(client):
    response = verify(client, "not-a-token")

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "bad_request"


def test_expired_token_is_400(client):
    user_id = register(client)
    settings = get_settings()
    expired = jwt.encode(
        {
            "sub": str(user_id),
            "type": "verify_email",
            "exp": datetime.now(UTC) - timedelta(minutes=1),
        },
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM,
    )

    assert verify(client, expired).status_code == 400


def test_login_token_cannot_verify_email(client):
    user_id = register(client)

    assert verify(client, create_access_token(user_id)).status_code == 400


def test_email_token_cannot_be_used_to_log_in(client):
    # The most important test here: without the "type" check, the link in
    # the email would work as a login token for 24 hours.
    user_id = register(client)
    headers = {"Authorization": f"Bearer {create_email_token(user_id)}"}

    response = client.post(
        "/v1/posts", json={"title": "t", "body": "b"}, headers=headers
    )

    assert response.status_code == 401


def test_token_for_deleted_user_is_400(client):
    assert verify(client, create_email_token(999999)).status_code == 400


def test_email_token_lives_24_hours():
    settings = get_settings()
    payload = jwt.decode(
        create_email_token(1), settings.SECRET_KEY, algorithms=[settings.ALGORITHM]
    )
    lifetime = payload["exp"] - datetime.now(UTC).timestamp()

    assert 23.9 * 3600 < lifetime <= 24 * 3600
