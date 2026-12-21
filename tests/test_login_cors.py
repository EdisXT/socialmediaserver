from sqlalchemy.exc import OperationalError

from app import models

ORIGIN = "http://127.0.0.1:5500"
HEADERS = {"Origin": ORIGIN}


def test_cross_origin_login_and_profile(client, session, test_user):
    session.get(models.User, test_user["id"]).is_verified = True
    session.commit()
    login = client.post(
        "/login", headers=HEADERS,
        data={"username": test_user["email"], "password": test_user["password"]},
    )
    assert login.status_code == 200
    assert login.headers["access-control-allow-origin"] == ORIGIN

    preflight = client.options("/users/me", headers={
        **HEADERS,
        "Access-Control-Request-Method": "GET",
        "Access-Control-Request-Headers": "authorization",
    })
    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == ORIGIN
    profile = client.get("/users/me", headers={
        **HEADERS, "Authorization": "Bearer " + login.json()["access_token"],
    })
    assert profile.status_code == 200
    assert profile.headers["access-control-allow-origin"] == ORIGIN
    assert profile.json()["id"] == test_user["id"]


def test_login_database_outage(client, session, monkeypatch):
    def unavailable(*args):
        raise OperationalError(None, None, Exception("private database details"))

    monkeypatch.setattr(session, "query", unavailable)
    response = client.post("/login", headers=HEADERS, data={
        "username": "synthetic@example.com", "password": "synthetic",
    })
    assert response.status_code == 503
    assert response.headers["access-control-allow-origin"] == ORIGIN
    assert response.json() == {"detail": "Sign-in is temporarily unavailable. Please try again later."}


def test_login_disallowed_origin(client):
    headers = {"Origin": "http://127.0.0.1:5501"}
    preflight = client.options("/login", headers={
        **headers, "Access-Control-Request-Method": "POST",
    })
    assert preflight.status_code == 400
    assert "access-control-allow-origin" not in preflight.headers
    response = client.post("/login", headers=headers, data={
        "username": "synthetic@example.com", "password": "synthetic",
    })
    assert response.status_code == 403
    assert "access-control-allow-origin" not in response.headers
