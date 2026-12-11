import base64
import json

import pytest

from app.database import get_db
from app.main import app


def create_post(client, headers, title="Hello", body="Hello world"):
    response = client.post(
        "/v1/posts", headers=headers, json={"title": title, "body": body}
    )
    assert response.status_code == 201
    return response.json()


def make_cursor(data) -> str:
    return base64.urlsafe_b64encode(json.dumps(data).encode()).decode()


# ---------- post list: keyset pagination ----------


def test_post_list_empty(client):
    response = client.get("/v1/posts")
    assert response.status_code == 200
    assert response.json() == {"post_list": [], "cursor": None}


def test_post_list_walks_all_pages_without_gaps_or_duplicates(client, make_user):
    user = make_user("pager@x.com")
    # All 5 posts are created inside ONE test transaction, so Postgres now() gives
    # them the SAME created_at. Only the (created_at, id) tuple keeps the order stable.
    created_ids = [
        create_post(client, user["headers"], title=f"p{n}")["id"] for n in range(5)
    ]

    seen, cursor = [], None
    while True:
        params = {"limit": 2} | ({"cursor": cursor} if cursor else {})
        page = client.get("/v1/posts", params=params).json()
        seen += [p["id"] for p in page["post_list"]]
        cursor = page["cursor"]
        if cursor is None:
            break

    assert seen == sorted(
        created_ids, reverse=True
    )  # newest first, none lost, none repeated


@pytest.mark.parametrize(
    "bad_cursor",
    [
        "not-base64!!",
        make_cursor({"id": 1}),  # missing created_at
        make_cursor({"created_at": "2026-01-01T00:00:00", "id": "abc"}),  # id not int
        make_cursor({"created_at": "2026-01-01T00:00:00", "id": 99999999999999999999}),
        make_cursor({"created_at": "not-a-date", "id": 1}),
    ],
)
def test_bad_cursor_is_400_not_500(client, bad_cursor):
    response = client.get("/v1/posts", params={"cursor": bad_cursor})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "bad_request"


@pytest.mark.parametrize("limit", [0, 101])
def test_limit_out_of_range_is_422(client, limit):
    assert client.get("/v1/posts", params={"limit": limit}).status_code == 422


# ---------- likes ----------


def test_like_is_idempotent_and_counted(client, make_user):
    author = make_user("author@x.com")
    fan = make_user("fan@x.com")
    post = create_post(client, author["headers"])
    url = f"/v1/posts/{post['id']}/like"

    assert client.put(url, headers=fan["headers"]).status_code == 204
    assert (
        client.put(url, headers=fan["headers"]).status_code == 204
    )  # same state, no 409
    assert client.put(url, headers=author["headers"]).status_code == 204

    listed = client.get("/v1/posts").json()["post_list"][0]
    assert listed["like_count"] == 2

    assert client.delete(url, headers=fan["headers"]).status_code == 204
    assert client.get("/v1/posts").json()["post_list"][0]["like_count"] == 1


def test_like_missing_post_is_404(client, make_user):
    user = make_user("u@x.com")
    assert (
        client.put("/v1/posts/999999/like", headers=user["headers"]).status_code == 404
    )
    assert (
        client.delete("/v1/posts/999999/like", headers=user["headers"]).status_code
        == 404
    )


# ---------- comments ----------


def test_comment_crud_and_policy(client, make_user):
    author = make_user("ca@x.com")
    stranger = make_user("cs@x.com")
    admin = make_user("cadmin@x.com", role="admin")
    post = create_post(client, author["headers"])

    created = client.post(
        f"/v1/posts/{post['id']}/comments",
        headers=author["headers"],
        json={"body": "  hi  "},
    )
    assert created.status_code == 201
    comment = created.json()
    assert comment["body"] == "hi"  # stripped
    url = f"/v1/comments/{comment['id']}"

    assert (
        client.patch(url, headers=stranger["headers"], json={"body": "x"}).status_code
        == 403
    )
    assert (
        client.patch(url, headers=admin["headers"], json={"body": "x"}).status_code
        == 403
    )
    edited = client.patch(url, headers=author["headers"], json={"body": "edited"})
    assert edited.status_code == 200 and edited.json()["body"] == "edited"

    assert client.delete(url, headers=stranger["headers"]).status_code == 403
    assert client.delete(url, headers=admin["headers"]).status_code == 204
    assert client.delete(url, headers=admin["headers"]).status_code == 404
    assert (
        client.patch(url, headers=author["headers"], json={"body": "x"}).status_code
        == 404
    )


def test_comments_on_missing_post_are_404(client, make_user):
    user = make_user("m@x.com")
    assert client.get("/v1/posts/999999/comments").status_code == 404
    response = client.post(
        "/v1/posts/999999/comments", headers=user["headers"], json={"body": "x"}
    )
    assert response.status_code == 404


def test_comment_list_pages_oldest_first(client, make_user):
    user = make_user("cl@x.com")
    post = create_post(client, user["headers"])
    url = f"/v1/posts/{post['id']}/comments"
    assert client.get(url).json() == {"comment_list": [], "cursor": None}

    ids = [
        client.post(url, headers=user["headers"], json={"body": f"c{n}"}).json()["id"]
        for n in range(3)
    ]
    first = client.get(url, params={"limit": 2}).json()
    second = client.get(url, params={"limit": 2, "cursor": first["cursor"]}).json()
    assert [c["id"] for c in first["comment_list"] + second["comment_list"]] == ids
    assert second["cursor"] is None

    assert client.get(url, params={"cursor": "garbage!!"}).status_code == 400


# ---------- auth edge cases ----------


@pytest.mark.parametrize(
    "authorization",
    ["Bearer not-a-jwt", "Bearer " + "x" * 10],
)
def test_bad_token_is_401(client, authorization):
    response = client.post(
        "/v1/posts",
        headers={"Authorization": authorization},
        json={"title": "t", "body": "b"},
    )
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_wrong_password_is_401(client, make_user):
    make_user("pw@x.com")
    response = client.post(
        "/v1/auth/login", data={"username": "pw@x.com", "password": "wrong-pass"}
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


# ---------- error format ----------


def test_unknown_route_uses_error_format(client):
    response = client.get("/v1/nope", headers={"X-Request-ID": "abc-123"})
    assert response.status_code == 404
    body = response.json()["error"]
    assert body["code"] == "not_found"
    assert body["request_id"] == "abc-123"
    assert response.headers["X-Request-ID"] == "abc-123"


def test_invalid_request_id_is_replaced(client):
    response = client.get("/health", headers={"X-Request-ID": "bad id with spaces"})
    assert response.headers["X-Request-ID"] != "bad id with spaces"
    assert len(response.headers["X-Request-ID"]) == 32  # uuid4().hex


def test_unhandled_error_is_generic_500(db):
    from fastapi.testclient import TestClient

    def broken_db():
        raise RuntimeError("secret internal detail")

    app.dependency_overrides[get_db] = broken_db
    try:
        # By default TestClient RE-RAISES server exceptions into the test.
        # raise_server_exceptions=False makes it return the 500 response instead.
        client = TestClient(app, raise_server_exceptions=False)
        response = client.get("/v1/posts/1")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 500
    body = response.json()["error"]
    assert body["code"] == "internal_error"
    assert "secret" not in response.text  # never leak the exception message
    assert response.headers["X-Request-ID"] == body["request_id"]
