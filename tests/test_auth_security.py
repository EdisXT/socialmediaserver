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
        "reset": oauth2.create_password_reset_token(user_id),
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


def test_local_email_links(client, test_user, mock_mail):
    verification = mock_mail[0]["text"].partition("?token=")[0]
    assert verification.endswith("http://127.0.0.1:8000/users/verify-email")
    response = client.post("/forgot-password", json={"email": test_user["email"]})
    assert response.status_code == 200
    reset = mock_mail[1]["text"].partition("?token=")[0]
    assert reset.endswith("http://127.0.0.1:5500/reset-password")
