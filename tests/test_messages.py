from datetime import datetime, timezone

from app import models, oauth2


def as_user(user):
    return {"Authorization": "Bearer " + oauth2.create_access_token({"user_id": user})}


def test_send_validation(client, test_user, test_user2, session):
    a, b = test_user["id"], test_user2["id"]
    body = {"receiver_id": b, "content": "ok"}
    assert client.post("/messages/", json=body).status_code == 401
    for overrides, code in [
        ({"content": "   \n"}, 422), ({"content": "x"*2001}, 422),
        ({"content": "\0"}, 422), ({"sender_id": b}, 422),
        ({"receiver_id": a}, 400), ({"receiver_id": 999}, 404),
    ]:
        assert client.post("/messages/", headers=as_user(a), json={**body, **overrides}).status_code == code
    assert not session.query(models.Message).count()
    assert not session.query(models.Notification).count()


def test_history_isolation_and_read_boundary(client, test_user, test_user2, session, monkeypatch):
    a, b = test_user["id"], test_user2["id"]
    third = models.User(email="third@example.com", password="unused")
    session.add(third)
    session.commit()
    c = third.id
    events = []
    monkeypatch.setattr("app.routers.message.publish", lambda db, event: events.append(event))
    content = '  <img src=x onerror="bad()"> 🌍\nsecond line  '

    def send(sender, receiver):
        response = client.post("/messages/", headers=as_user(sender),
                               json={"receiver_id": receiver, "content": content})
        assert response.status_code == 201
        assert response.json()["content"] == content.strip()
        return response.json()["id"]

    def history(user, peer):
        return client.get(f"/messages/{peer}?mark_read=false", headers=as_user(user)).json()

    def ack(user, peer, boundary):
        return client.post(f"/messages/{peer}/read", headers=as_user(user),
                           json={"through_message_id": boundary}).status_code

    first = send(a, b)
    assert session.query(models.Message).count() == session.query(models.Notification).count() == 1
    reply = send(b, a)
    last = send(a, b)
    assert len(events) == 3
    assert all(set(event.model_dump()) == {"type", "message_id", "sender_id", "receiver_id"} for event in events)
    assert history(c, b)["messages"] == history(c, a)["messages"] == []
    assert client.get("/messages/conversations", headers=as_user(c)).json() == []
    assert client.get("/notifications/unread-count", headers=as_user(c)).json()["unread_count"] == 0
    for args in [(c, a, first), (c, b, reply), (b, c, first), (b, a, reply)]:
        assert ack(*args) == 404
        assert not session.query(models.Message).filter_by(is_read=True).count()
    inbox = client.get("/messages/conversations", headers=as_user(b)).json()
    assert len(inbox) == 1 and inbox[0]["unread_count"] == 2
    assert inbox[0]["user"]["id"] == a and inbox[0]["last_message"] == content.strip()
    assert history(b, a)["first_unread_message_id"] == first
    assert ack(b, a, first) == ack(b, a, first) == 204
    assert len(events) == 4 and events[-1].through_message_id == first
    assert history(b, a)["first_unread_message_id"] == last
    legacy = client.get(f"/messages/{a}", headers=as_user(b)).json()
    assert legacy["first_unread_message_id"] == last
    assert [row["is_read"] for row in legacy["messages"]] == [True, False, True]
    assert history(b, a)["first_unread_message_id"] is None
    assert history(a, b)["first_unread_message_id"] == reply
    assert client.get("/notifications/unread-count", headers=as_user(b)).json()["unread_count"] == 2


def test_ties_old_messages_and_limit(authorized_client, test_user, test_user2, session):
    a, b = test_user["id"], test_user2["id"]
    now = datetime.now(timezone.utc)
    session.add_all(models.Message(sender_id=a, receiver_id=b, content=str(i)*2001,
                                   created_at=now) for i in range(29))
    session.commit()
    assert authorized_client.get("/messages/conversations").json()[0]["last_message"] == "28"*2001
    messages = authorized_client.get(f"/messages/{b}").json()["messages"]
    assert [item["id"] for item in messages] == list(range(1, 30))
    body = {"receiver_id": b, "content": "x"*2000}
    assert authorized_client.post("/messages/", json=body).status_code == 201
    assert authorized_client.post("/messages/", json=body).status_code == 429
    assert session.query(models.Notification).count() == 1
