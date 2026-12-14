import pytest

from app.config import get_settings
from app.ratelimit import RateLimiter


@pytest.fixture
def limits(monkeypatch):
    def set_(**values):
        for name, value in values.items():
            monkeypatch.setattr(get_settings(), name, value)

    return set_


def login(client, password="mala-clave", email="demo@electra.ai"):
    return client.post("/auth/login", json={"email": email, "password": password})


def test_limiter_window_slides():
    now = [0.0]
    rl = RateLimiter(clock=lambda: now[0])
    assert [rl.allow("k", 2, 60) for _ in range(2)] == [0, 0]
    assert rl.allow("k", 2, 60) == 60
    now[0] = 61
    assert rl.allow("k", 2, 60) == 0
    assert rl.allow("otra", 0, 60) == 0  # 0 desactiva el límite


def test_login_blocks_after_repeated_failures_even_with_right_password(client, limits):
    limits(login_attempts=3)
    assert [login(client).status_code for _ in range(3)] == [401, 401, 401]
    r = login(client, "demo12345")
    assert r.status_code == 429 and int(r.headers["Retry-After"]) > 0


def test_successful_login_clears_the_counter(client, limits):
    limits(login_attempts=3)
    for _ in range(3):
        login(client), login(client)
        assert login(client, "demo12345").status_code == 200


def test_register_is_limited_per_ip(client, limits):
    limits(register_per_hour=2)
    codes = [client.post("/auth/register", json={"email": f"u{i}@x.co", "name": "u", "password": "supersecret"}).status_code
             for i in range(3)]
    assert codes == [201, 201, 429]


def test_chat_is_limited_per_user_per_minute(client, auth, limits):
    limits(chat_per_minute=2)
    headers = auth()
    codes = [client.post("/chat", json={"message": "hola"}, headers=headers).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    client.post("/auth/register", json={"email": "otro@x.co", "name": "o", "password": "supersecret"})
    assert client.post("/chat", json={"message": "hola"}, headers=auth("otro@x.co", "supersecret")).status_code == 200


def test_chat_has_a_global_daily_cap(client, auth, limits):
    limits(chat_per_day=1)
    assert client.post("/chat", json={"message": "hola"}, headers=auth()).status_code == 200
    r = client.post("/chat", json={"message": "hola"}, headers=auth())
    assert r.status_code == 429 and "hoy" in r.json()["detail"]
