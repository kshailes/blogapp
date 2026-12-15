import redis
from sqlalchemy import update

from app.cache import get_redis
from app.main import app
from app.models import Post


def make_post(client, headers, title="Hello", body="World") -> int:
    response = client.post(
        "/v1/posts", json={"title": title, "body": body}, headers=headers
    )
    assert response.status_code == 201
    return response.json()["id"]


def test_first_get_fills_cache_with_ttl(client, make_user, fake_redis):
    alice = make_user("alice@example.com")
    post_id = make_post(client, alice["headers"])

    assert fake_redis.get(f"post:v1:{post_id}") is None  # nothing cached yet

    response = client.get(f"/v1/posts/{post_id}")

    assert response.status_code == 200
    assert fake_redis.get(f"post:v1:{post_id}") is not None
    assert 0 < fake_redis.ttl(f"post:v1:{post_id}") <= 60


def test_second_get_comes_from_cache_not_db(client, make_user, db):
    alice = make_user("alice@example.com")
    post_id = make_post(client, alice["headers"], title="Old title")
    client.get(f"/v1/posts/{post_id}")  # fills the cache

    # Change the row behind the API's back. The cache does not know.
    db.execute(update(Post).where(Post.id == post_id).values(title="Changed in DB"))
    db.flush()

    response = client.get(f"/v1/posts/{post_id}")

    assert response.json()["title"] == "Old title"  # proves it came from Redis


def test_patch_deletes_cached_copy(client, make_user, fake_redis):
    alice = make_user("alice@example.com")
    post_id = make_post(client, alice["headers"], title="Old title")
    client.get(f"/v1/posts/{post_id}")

    client.patch(
        f"/v1/posts/{post_id}", json={"title": "New title"}, headers=alice["headers"]
    )

    assert fake_redis.get(f"post:v1:{post_id}") is None
    assert client.get(f"/v1/posts/{post_id}").json()["title"] == "New title"


def test_delete_deletes_cached_copy(client, make_user):
    alice = make_user("alice@example.com")
    post_id = make_post(client, alice["headers"])
    client.get(f"/v1/posts/{post_id}")

    assert (
        client.delete(f"/v1/posts/{post_id}", headers=alice["headers"]).status_code
        == 204
    )

    assert client.get(f"/v1/posts/{post_id}").status_code == 404


def test_missing_post_is_not_cached(client, fake_redis):
    assert client.get("/v1/posts/999999").status_code == 404
    assert fake_redis.get("post:v1:999999") is None


def test_redis_down_still_serves_from_db(client, make_user):
    alice = make_user("alice@example.com")
    post_id = make_post(client, alice["headers"], title="Still works")

    # Port 1 has nothing listening: every Redis call fails fast.
    broken = redis.Redis(port=1, socket_connect_timeout=0.2, socket_timeout=0.2)
    app.dependency_overrides[get_redis] = lambda: broken

    response = client.get(f"/v1/posts/{post_id}")
    assert response.status_code == 200
    assert response.json()["title"] == "Still works"

    patched = client.patch(
        f"/v1/posts/{post_id}", json={"title": "Edited"}, headers=alice["headers"]
    )
    assert patched.status_code == 200
