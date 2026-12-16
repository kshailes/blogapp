import fakeredis
import redis

from app.cache import get_redis
from app.config import get_settings
from app.main import app
from app.ratelimit import hit


def login(client, email, password):
    return client.post("/v1/auth/login", data={"username": email, "password": password})


def test_hit_counts_blocks_and_always_expires():
    r = fakeredis.FakeRedis(decode_responses=True)
    assert hit(r, "k", limit=2, window_seconds=60) is None  # 1st
    assert hit(r, "k", limit=2, window_seconds=60) is None  # 2nd
    retry_after = hit(r, "k", limit=2, window_seconds=60)  # 3rd: blocked
    assert 1 <= retry_after <= 60
    assert r.ttl("k") > 0  # the key always has a timer


def test_window_does_not_slide_forward():
    r = fakeredis.FakeRedis(decode_responses=True)
    hit(r, "k", limit=5, window_seconds=60)
    r.expire("k", 10)  # pretend 50 seconds passed
    hit(r, "k", limit=5, window_seconds=60)
    assert r.ttl("k") <= 10  # NX: the 2nd hit did NOT reset the timer to 60


def test_sixth_wrong_password_is_429(client, make_user):
    make_user("victim@x.com")
    for _ in range(5):
        assert login(client, "victim@x.com", "wrong-pass").status_code == 401
    response = login(client, "victim@x.com", "wrong-pass")
    assert response.status_code == 429
    assert response.json()["error"]["code"] == "too_many_requests"
    assert int(response.headers["Retry-After"]) > 0


def test_locked_even_with_correct_password(client, make_user):
    make_user("victim2@x.com", password="right-password")
    for _ in range(5):
        login(client, "victim2@x.com", "wrong-pass")
    assert login(client, "victim2@x.com", "right-password").status_code == 429


def test_email_case_and_spaces_cannot_bypass_limit(client, make_user):
    make_user("case@x.com")
    for _ in range(5):
        login(client, "case@x.com", "wrong-pass")
    assert login(client, "  CASE@X.COM ", "wrong-pass").status_code == 429


def test_success_resets_email_counter(client, make_user):
    make_user("ok@x.com", password="right-password")
    for _ in range(4):
        login(client, "ok@x.com", "wrong-pass")
    assert login(client, "ok@x.com", "right-password").status_code == 200
    for _ in range(5):
        assert login(client, "ok@x.com", "wrong-pass").status_code == 401


def test_ip_limit_covers_many_emails(client, monkeypatch):
    # Password spraying: one IP, many different accounts.
    # Shrink the limit for this test only (100 slow argon2 checks would take ~20 s).
    monkeypatch.setattr(get_settings(), "LOGIN_MAX_PER_IP", 3)
    for n in range(3):
        assert login(client, f"user{n}@x.com", "wrong-pass").status_code == 401
    assert login(client, "one-more@x.com", "wrong-pass").status_code == 429


def test_redis_down_login_still_works(client, make_user):
    make_user("down@x.com", password="right-password")
    broken = redis.Redis(port=1, socket_connect_timeout=0.2, socket_timeout=0.2)
    app.dependency_overrides[get_redis] = lambda: broken
    assert login(client, "down@x.com", "right-password").status_code == 200
    assert login(client, "down@x.com", "wrong-pass").status_code == 401
