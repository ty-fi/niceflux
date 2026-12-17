"""Sign in with the Miniflux account (decision 015)."""

from niceflux import auth

from conftest import FakeMiniflux, sign_in


def test_api_needs_a_session(miniflux, make_app):
    client = make_app(FakeMiniflux(miniflux.user()))
    assert client.get("/niceflux/api/home").status_code == 401
    assert client.get("/niceflux/api/session").status_code == 401


def test_sign_in_sets_a_secure_cookie_and_signs_out(miniflux, make_app):
    client = make_app(FakeMiniflux(miniflux.user()))

    response = sign_in(client)
    assert response.status_code == 200
    cookie = response.headers["set-cookie"]
    assert auth.COOKIE in cookie and "HttpOnly" in cookie and "Secure" in cookie and "SameSite=lax" in cookie
    assert "Path=/niceflux" in cookie  # never sent along with Nextflux's own requests
    assert client.get("/niceflux/api/session").status_code == 200

    # niceflux stores only a digest of the token
    token = client.cookies.get(auth.COOKIE)
    stored = [r[0] for r in miniflux.conn.execute("SELECT id FROM niceflux.sessions")]
    assert token not in stored and len(stored) == 1

    client.post("/niceflux/logout")
    assert client.get("/niceflux/api/session").status_code == 401


def test_wrong_password_and_rate_limit(miniflux, make_app):
    client = make_app(FakeMiniflux(miniflux.user()))
    for _ in range(auth.MAX_FAILED_LOGINS):
        assert sign_in(client, password="wrong").status_code == 401
    assert sign_in(client).status_code == 429  # even the right password waits a minute


def test_only_the_api_keys_user_can_sign_in(miniflux, make_app):
    fake = FakeMiniflux(miniflux.user())
    fake.other_users["guest"] = ("pw", 999)
    client = make_app(fake)
    assert sign_in(client, "guest", "pw").status_code == 403


def test_sign_out_everywhere(miniflux, make_app):
    fake = FakeMiniflux(miniflux.user())
    phone, laptop = make_app(fake), make_app(fake)
    sign_in(phone), sign_in(laptop)

    assert phone.post("/niceflux/api/sessions/revoke").status_code == 200
    assert laptop.get("/niceflux/api/session").status_code == 401


def test_sign_in_with_a_miniflux_api_token(miniflux, make_app):
    """The overlay borrows Nextflux's stored account, which may be an API token (026)."""
    fake = FakeMiniflux(miniflux.user())
    fake.tokens = {"good-token": fake.user_id, "someone-elses": 999}
    client = make_app(fake)

    assert client.post("/niceflux/login", json={"token": "bad"}).status_code == 401
    assert client.post("/niceflux/login", json={"token": "someone-elses"}).status_code == 403
    assert client.post("/niceflux/login", json={}).status_code == 422
    assert client.post("/niceflux/login", json={"token": "good-token"}).status_code == 200
    assert client.get("/niceflux/api/session").status_code == 200
