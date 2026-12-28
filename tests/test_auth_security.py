from time import time

import pytest
from jose import jwt

from app import oauth2
from app.config import settings
from tests import database


def authorize(client, token):
    return client.get("/users/me", headers={"Authorization": f"Bearer {token}"})


def test_legacy_access(client, test_user):
    claims = {"user_id": test_user["id"], "exp": int(time()) + 60}
    token = jwt.encode(claims, settings.secret_key, algorithm=settings.algorithm)
    response = authorize(client, token)
    assert response.status_code == 200
    assert response.json()["id"] == test_user["id"]


def test_reject_non_access_tokens(client, test_user):
    user_id = test_user["id"]
    claims = {"user_id": user_id, "exp": int(time()) + 60}

    def sign(payload):
        return jwt.encode(payload, settings.secret_key, algorithm=settings.algorithm)

    invalid = {
        "malformed": "invalid",
        "verification": oauth2.create_email_verification_token(user_id),
        "reset": oauth2.create_password_reset_token(user_id, "synthetic-hash"),
        "wrong signature": jwt.encode(claims, "different-test-key", algorithm=settings.algorithm),
        "wrong algorithm": jwt.encode(claims, settings.secret_key, algorithm="HS512"),
        "missing id": sign({"exp": claims["exp"]}),
        "missing expiry": sign({"user_id": user_id, "type": "access"}),
        "expired": sign({**claims, "type": "access", "exp": int(time()) - 10}),
        "expired legacy": sign({**claims, "exp": int(time()) - 10}),
        "bad expiry": sign({**claims, "exp": None}),
        "unknown purpose": sign({**claims, "type": "other"}),
        "null purpose": sign({**claims, "type": None}),
        "nonexistent user": sign({**claims, "type": "access", "user_id": user_id + 1}),
    }
    for value in (True, 0, -1, 1.0, "1", None, [], 2**31):
        invalid[f"invalid id {value!r}"] = sign({**claims, "user_id": value})
    for case, token in invalid.items():
        response = authorize(client, token)
        assert response.status_code == 401, case
        assert response.headers["www-authenticate"] == "Bearer", case


def test_unverified_login(client, test_user):
    response = client.post("/login", data={
        "username": test_user["email"], "password": test_user["password"]
    })
    assert response.status_code == 403
    assert "verify" in response.json()["detail"]


@pytest.mark.parametrize("key,value", [
    ("DATABASE_HOSTNAME", "remote.invalid"),
    ("DATABASE_PORT", "22"),
    ("DATABASE_NAME", "other?host=remote"),
    ("DATABASE_NAME", "already_test"),
])
def test_db_guard(monkeypatch, key, value):
    monkeypatch.setenv(key, value)
    with pytest.raises(RuntimeError):
        database.test_database_url()


@pytest.fixture
def capture_local_mail(mock_mail, monkeypatch):
    """Capture generated local link text before the network guard."""
    monkeypatch.setattr("app.email_utils._deliver", mock_mail.append)


@pytest.mark.usefixtures("capture_local_mail")
def test_local_email_links(client, test_user, mock_mail):
    verification = mock_mail[0]["text"].partition("?token=")[0]
    assert verification.endswith("http://127.0.0.1:8000/users/verify-email")
    response = client.post("/forgot-password", json={"email": test_user["email"]})
    assert response.status_code == 200
    reset = mock_mail[1]["text"].partition("#token=")[0]
    assert reset.endswith("http://127.0.0.1:5500/reset-password/")


@pytest.mark.usefixtures("capture_local_mail")
def test_mail_tokens_have_purpose_and_expiry(client, test_user, mock_mail):
    user_id = test_user["id"]
    for purpose, verify in [("password_reset", oauth2.verify_password_reset_token),
                            ("email_verification", oauth2.verify_email_verification_token)]:
        for bad in ({"user_id": user_id}, {"user_id": True, "exp": int(time()) + 60},
                    {"user_id": user_id, "exp": int(time()) - 1}, {"user_id": user_id, "exp": None}):
            assert verify(jwt.encode({"type": purpose, **bad}, settings.secret_key,
                                     algorithm=settings.algorithm)) is None
        assert verify(oauth2.create_access_token({"user_id": user_id})) is None
    verification = mock_mail[0]["text"].partition("?token=")[2].split()[0]
    assert client.get("/users/verify-email", params={"token": verification}).status_code == 200
    assert client.post("/forgot-password", json={"email": test_user["email"]}).status_code == 200
    reset = mock_mail[1]["text"].partition("#token=")[2].split()[0]
    assert oauth2.verify_email_verification_token(reset) is None
    assert oauth2.verify_password_reset_token(verification) is None
    assert client.post("/reset-password", json={"token": reset, "new_password": " "}).status_code == 422
    assert client.post("/reset-password", json={"token": reset, "new_password": "updated-pass"}).status_code == 200
    assert client.post("/login", data={"username": test_user["email"], "password": "updated-pass"}).status_code == 200


def test_environment_policy(monkeypatch, mock_mail):
    from app import email_utils
    from app.config import LIVE_ORIGINS, LOCAL_ORIGINS

    assert settings.browser_origins == LOCAL_ORIGINS
    email_utils.send_verification_email("a@example.com", "synthetic")
    assert not mock_mail
    monkeypatch.setattr(settings, "api_url", "https://api.emberlylife.net")
    assert not settings.browser_origins
    email_utils.send_password_reset_email("a@example.com", "synthetic")
    assert not mock_mail
    monkeypatch.setattr(settings, "frontend_url", "https://emberlylife.net")
    assert settings.browser_origins == LIVE_ORIGINS and not settings.local_media_enabled
    email_utils.send_verification_email("a@example.com", "synthetic")
    email_utils.send_password_reset_email("a@example.com", "synthetic")
    assert "https://api.emberlylife.net/users/verify-email?token=synthetic" in mock_mail[0]["text"]
    assert "https://emberlylife.net/reset-password/#token=synthetic" in mock_mail[1]["text"]


def test_validation_does_not_echo_credentials(client):
    response = client.post("/reset-password", json={"new_password": "synthetic-private" * 6})
    assert response.status_code == 422
    assert "synthetic-private" not in response.text
    assert response.headers["referrer-policy"] == "no-referrer"


def test_reject_invalid_database_text(client, test_user):
    assert client.post("/login", data={"username": test_user["email"], "password": "bad\0"}).status_code == 403
    headers = {"Authorization": "Bearer " + oauth2.create_access_token({"user_id": test_user["id"]})}
    for url in ("/users/search?query=a%00", "/posts/?search=a%00", "/posts/?trip_type=a%00"):
        assert client.get(url, headers=headers).status_code == 422
    assert client.put("/users/profile", headers=headers, json={"bio": "a\0b"}).status_code == 422
    assert client.post("/posts/", headers=headers,
                       json={"title": "t", "content": "c", "trip_type": "\0"}).status_code == 422


def test_live_templates_reject_local_settings():
    from pydantic import ValidationError
    from app.config import Settings

    config = {**settings.model_dump(), "require_live_settings": True, "allow_local_media": False,
              "api_url": "https://api.emberlylife.net", "frontend_url": "https://emberlylife.net",
              "resend_api_key": "re_" + "s" * 32}
    assert not Settings(_env_file=None, **config).local_media_enabled
    for invalid in ({"frontend_url": "http://localhost:5500"}, {"api_url": "http://127.0.0.1:8000"},
                    {"allow_local_media": True}, {"secret_key": ""}, {"resend_api_key": "disabled"},
                    {"resend_api_key": "wrong-credential-without-provider-prefix"}):
        with pytest.raises(ValidationError):
            Settings(_env_file=None, **{**config, **invalid})


@pytest.mark.parametrize("credential", ["database_password", "secret_key", "email_password"])
@pytest.mark.parametrize("require_live", [True, False])
def test_live_mail_rejects_reused_credentials(credential, require_live):
    from pydantic import ValidationError
    from app.config import Settings

    # Even a password that looks like a provider key must never be sent to Resend.
    shared = "re_" + "x" * 32
    config = {**settings.model_dump(), "require_live_settings": require_live, "allow_local_media": False,
              "api_url": "https://api.emberlylife.net", "frontend_url": "https://emberlylife.net",
              credential: shared, "resend_api_key": shared}
    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None, **config)
    assert shared not in str(error.value)


def test_provider_error_is_private(client, test_user, monkeypatch, caplog):
    def fail(params):
        raise RuntimeError("private-provider-response")

    monkeypatch.setattr("app.email_utils._deliver", fail)
    for path, expected in (("/forgot-password", 200), ("/resend-verification", 503)):
        response = client.post(path, json={"email": test_user["email"]})
        assert response.status_code == expected
        assert "private-provider-response" not in response.text + caplog.text


@pytest.mark.usefixtures("capture_local_mail")
def test_reset_is_private_and_single_use(client, test_user, mock_mail):
    known = client.post("/forgot-password", json={"email": test_user["email"]})
    unknown = client.post("/forgot-password", json={"email": "absent@example.com"})
    assert known.status_code == unknown.status_code == 200
    assert known.json() == unknown.json()
    assert len(mock_mail) == 2  # Registration and the one existing account.
    token = mock_mail[-1]["text"].partition("#token=")[2].split()[0]
    user_id = test_user["id"]
    payload = jwt.get_unverified_claims(token)
    assert "password" not in payload
    assert payload["user_id"] == user_id

    def reset(value):
        return client.post("/reset-password", json={"token": value, "new_password": "test-new-pass"})

    for overrides in ({"exp": int(time())-10}, {"state": None}, {"state": "invalid"},
                      {"user_id": user_id+1}, {"type": "access"}):
        bad = jwt.encode({**payload, **overrides}, settings.secret_key, algorithm=settings.algorithm)
        assert reset(bad).status_code == 400
    assert reset(token).status_code == 200
    assert reset(token).status_code == 400
    assert client.post("/login", data={
        "username": test_user["email"], "password": test_user["password"]
    }).json()["detail"] == "Invalid Credentials"
    assert client.post("/forgot-password", json={"email": test_user["email"]}).status_code == 200
    fresh = mock_mail[-1]["text"].partition("#token=")[2].split()[0]
    assert reset(fresh).status_code == 200
