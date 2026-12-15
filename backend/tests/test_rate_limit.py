"""Limits on logins and sign-ups, and whose word we take for a visitor's address."""

import httpx2
import pytest

from app import rate_limit
from app.config import get_settings
from app.errors import TooManyRequestsError
from app.rate_limit import Limiter
from app.services import auth as auth_service

EMAIL = "asha@example.com"
PASSWORD = "correct horse battery"


class Clock:
    now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture(autouse=True)
def fast_passwords(monkeypatch) -> None:
    """Real hashing is slow on purpose; these tests log in a lot."""
    monkeypatch.setattr(auth_service, "hash_password", lambda password: f"plain:{password}")
    monkeypatch.setattr(
        auth_service, "verify_password", lambda password, hashed: hashed == f"plain:{password}"
    )


def web(ip: str, secret: str | None = None) -> dict[str, str]:
    """Headers as our own website sends them."""
    return {"X-Web-Secret": secret or get_settings().web_proxy_secret, "X-Visitor-IP": ip}


async def register(client: httpx2.AsyncClient, email: str = EMAIL, **headers: str):
    body = {"email": email, "password": PASSWORD, "full_name": "Asha Rao"}
    return await client.post("/auth/register", json=body, headers=headers)


async def log_in(
    client: httpx2.AsyncClient, ip: str, password: str = "wrong", email: str = EMAIL
) -> httpx2.Response:
    body = {"email": email, "password": password}
    return await client.post("/auth/login", json=body, headers=web(ip))


# --- the counter itself -------------------------------------------------------------------------


def test_tries_come_back_as_the_window_moves_on() -> None:
    clock = Clock()
    limiter = Limiter(2, 60, clock)
    limiter.take("a")
    clock.now += 20
    limiter.take("a")
    with pytest.raises(TooManyRequestsError) as error:
        limiter.take("a")
    assert error.value.headers == {"Retry-After": "40"}  # until the first try is a minute old
    limiter.take("b")  # someone else isn't affected
    clock.now += 40
    limiter.take("a")


def test_refused_tries_do_not_make_the_wait_longer() -> None:
    clock = Clock()
    limiter = Limiter(1, 60, clock)
    limiter.take("a")
    for _ in range(50):
        with pytest.raises(TooManyRequestsError):
            limiter.take("a")
    clock.now += 60
    limiter.take("a")


def test_memory_stays_bounded(monkeypatch) -> None:
    monkeypatch.setattr(rate_limit, "MAX_KEYS", 3)
    clock = Clock()
    limiter = Limiter(1, 60, clock)
    for key in "abcde":
        limiter.take(key)
    assert list(limiter._tries) == ["c", "d", "e"]
    clock.now += 60
    limiter.take("f")
    assert list(limiter._tries) == ["f"]


@pytest.mark.parametrize(
    ("seconds", "words"), [(1, "1 minute "), (60, "1 minute "), (61, "2 minutes ")]
)
def test_the_message_says_how_long_to_wait(seconds, words) -> None:
    assert f"Please wait {words}and try again" in TooManyRequestsError(seconds).detail


# --- logging in ---------------------------------------------------------------------------------


async def test_wrong_passwords_are_limited_without_locking_out_the_owner(client) -> None:
    await register(client)
    for _ in range(10):
        assert (await log_in(client, "203.0.113.1")).status_code == 401
    refused = await log_in(client, "203.0.113.1", PASSWORD)  # even the right one, from there
    assert refused.status_code == 429
    assert 0 < int(refused.headers["Retry-After"]) <= 15 * 60
    assert "15 minutes" in refused.json()["detail"]
    # The real Asha, somewhere else, gets in. So does another account from the guesser's address.
    assert (await log_in(client, "198.51.100.7", PASSWORD)).status_code == 200
    assert (await log_in(client, "203.0.113.1", email="b@example.com")).status_code == 401


async def test_spelling_the_email_differently_is_the_same_account(client) -> None:
    await register(client)
    for _ in range(10):
        await log_in(client, "203.0.113.1")
    assert (await log_in(client, "203.0.113.1", email="ASHA@Example.com")).status_code == 429


async def test_logging_in_clears_the_wrong_tries(client) -> None:
    await register(client)
    for _ in range(2):
        for _ in range(9):
            assert (await log_in(client, "203.0.113.1")).status_code == 401
        assert (await log_in(client, "203.0.113.1", PASSWORD)).status_code == 200


async def test_one_visitor_cannot_try_many_accounts(client, monkeypatch) -> None:
    monkeypatch.setattr(rate_limit.logins, "limit", 3)
    for n in range(3):
        assert (await log_in(client, "203.0.113.1", email=f"p{n}@example.com")).status_code == 401
    assert (await log_in(client, "203.0.113.1", email="p9@example.com")).status_code == 429
    assert (await log_in(client, "203.0.113.2", email="p9@example.com")).status_code == 401


# --- signing up ---------------------------------------------------------------------------------


async def test_sign_ups_are_limited_per_visitor(client, monkeypatch) -> None:
    monkeypatch.setattr(rate_limit.sign_ups, "limit", 2)
    here, elsewhere = web("203.0.113.1"), web("203.0.113.2")
    assert (await register(client, "a@example.com", **here)).status_code == 201
    assert (await register(client, "a@example.com", **here)).status_code == 409  # counts too
    assert (await register(client, "b@example.com", **here)).status_code == 429
    assert (await register(client, "b@example.com", **elsewhere)).status_code == 201


async def test_a_form_mistake_is_not_counted(client, monkeypatch) -> None:
    monkeypatch.setattr(rate_limit.sign_ups, "limit", 1)
    here = web("203.0.113.1")
    assert (await register(client, "not-an-email", **here)).status_code == 422
    assert (await register(client, **here)).status_code == 201


# --- who the visitor is -------------------------------------------------------------------------


@pytest.mark.parametrize(
    "headers",
    [
        lambda n: {"X-Visitor-IP": f"203.0.113.{n}"},
        lambda n: {"X-Visitor-IP": f"203.0.113.{n}", "X-Web-Secret": "a guess"},
        lambda n: {"X-Forwarded-For": f"203.0.113.{n}"},
        lambda n: web(f"made-up-{n}"),
    ],
    ids=["no secret", "wrong secret", "forwarded-for", "not an address"],
)
async def test_an_address_we_cannot_trust_does_not_give_new_tries(
    client, monkeypatch, headers
) -> None:
    monkeypatch.setattr(rate_limit.sign_ups, "limit", 2)
    for n, expected in enumerate([201, 201, 429]):
        response = await register(client, f"p{n}@example.com", **headers(n))
        assert response.status_code == expected


async def test_one_home_network_is_one_visitor(client, monkeypatch) -> None:
    """With IPv6 a single connection owns a whole /64 and can use any address in it."""
    monkeypatch.setattr(rate_limit.sign_ups, "limit", 1)
    same, other = web("2001:db8:0:1::abcd"), web("2001:db8:0:2::1")
    assert (await register(client, "a@example.com", **web("2001:db8:0:1::1"))).status_code == 201
    assert (await register(client, "b@example.com", **same)).status_code == 429
    assert (await register(client, "b@example.com", **other)).status_code == 201
