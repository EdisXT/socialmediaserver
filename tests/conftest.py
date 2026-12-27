from contextlib import nullcontext
import asyncio
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from tests import database

from app import models, email_utils
from app.main import app
from app.oauth2 import create_access_token
from app.database import get_db, Base


@pytest.fixture(scope="session")
def test_engine():
    engine = create_engine(database.test_database_url())
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture()
def session(test_engine):
    # Keep DDL, data and route-level commits inside one rollback per test.
    with test_engine.connect() as connection:
        transaction = connection.begin()
        try:
            schema = f"pytest_{uuid4().hex}"
            connection.exec_driver_sql(f"CREATE SCHEMA {schema}")
            connection.exec_driver_sql(f"SET LOCAL search_path TO {schema}")
            Base.metadata.create_all(bind=connection)
            with Session(bind=connection, autoflush=False, join_transaction_mode="create_savepoint") as db:
                yield db
        finally:
            transaction.rollback()


@pytest.fixture(autouse=True)
def mock_mail(monkeypatch):
    outbox = []
    monkeypatch.setattr(email_utils.settings, "resend_api_key", "test")
    monkeypatch.setattr(email_utils.resend.Emails, "send", outbox.append)
    return outbox


@pytest.fixture()
def client(session, monkeypatch):
    # Rollback fixtures have no committed notifications. Never start the real
    # listener against ambient settings or open a non-test socket auth session.
    async def isolated_listener(hub):
        hub.ready = True
        await asyncio.Event().wait()

    monkeypatch.setattr("app.main.listen", isolated_listener)
    monkeypatch.setattr("app.routers.realtime.SessionLocal", lambda: nullcontext(session))

    def override_get_db():
        yield session

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)


@pytest.fixture
def test_user2(client):
    user_data = {
        "email": "hello22@example.com",
        "username": "testuser2",
        "password": "password123"
    }

    res = client.post("/users/", json=user_data)

    assert res.status_code == 201

    new_user = res.json()
    new_user["password"] = user_data["password"]

    return new_user


@pytest.fixture
def test_user(client):
    user_data = {
        "email": "hello@example.com",
        "username": "testuser",
        "password": "password123"
    }

    res = client.post("/users/", json=user_data)

    assert res.status_code == 201

    new_user = res.json()
    new_user["password"] = user_data["password"]

    return new_user


@pytest.fixture
def token(test_user):
    return create_access_token(
        {"user_id": test_user["id"]}
    )


@pytest.fixture
def authorized_client(client, token):
    client.headers = {
        **client.headers,
        "Authorization": f"Bearer {token}"
    }

    return client


@pytest.fixture
def test_posts(test_user, session, test_user2):
    posts_data = [
        {
            "title": "first title",
            "content": "first content",
            "user_id": test_user["id"]
        },
        {
            "title": "second title",
            "content": "second content",
            "user_id": test_user["id"]
        },
        {
            "title": "third title",
            "content": "third content",
            "user_id": test_user["id"]
        },
        {
            "title": "fourth title",
            "content": "fourth content",
            "user_id": test_user2["id"]
        }
    ]

    posts = [
        models.Post(**post)
        for post in posts_data
    ]

    session.add_all(posts)
    session.commit()

    return session.query(models.Post).all()