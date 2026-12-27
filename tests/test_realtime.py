from contextlib import ExitStack
from time import time

import pytest
from jose import jwt
from starlette.websockets import WebSocketDisconnect

from app import oauth2
from app.config import settings
from app.main import app
from app.realtime.events import Created
from app.realtime.hub import Hub

PATH = "/ws/messages"
LOCAL = {"Host": "127.0.0.1:8000", "Origin": "http://127.0.0.1:5500"}


def signed(user, seconds):
    return jwt.encode({"type": "access", "user_id": user, "exp": int(time()) + seconds},
                      settings.secret_key, algorithm=settings.algorithm)


def auth(socket, token):
    socket.send_json({"type": "auth", "token": token})


def closed(socket, code):
    with pytest.raises(WebSocketDisconnect) as error:
        socket.receive_json()
    assert error.value.code == code


def test_socket_policy(client, test_user, caplog):
    user = test_user["id"]
    for origin in ({}, {"Origin": "https://other.invalid"}, {"Origin": "https://emberlylife.net"}):
        with pytest.raises(WebSocketDisconnect), client.websocket_connect(PATH, headers=origin):
            pytest.fail("unexpected upgrade")
    with pytest.raises(WebSocketDisconnect), client.websocket_connect(PATH + "?test=1", headers=LOCAL):
        pytest.fail("unexpected query")
    for token in ("bad-token", signed(user, -1), signed(999, 60),
                  oauth2.create_password_reset_token(user, "synthetic-hash"), oauth2.create_email_verification_token(user)):
        with client.websocket_connect(PATH, headers=LOCAL) as ws:
            auth(ws, token)
            closed(ws, 4401)
        assert token not in caplog.text
    for frame in ("[]", "{", "x"*4097, '{"type":"subscribe"}'):
        with client.websocket_connect(PATH, headers=LOCAL) as ws:
            ws.send_text(frame)
            closed(ws, 1008)
    with client.websocket_connect(PATH, headers=LOCAL) as ws:
        ws.send_bytes(b"invalid")
        closed(ws, 1008)
    assert not app.state.hub.clients and not app.state.hub.pending


def test_socket_lifecycle(client, token, test_user, caplog):
    for packet in ({"type": "subscribe", "user_id": 2}, {"type": "send"}, {"type": "ping"}):
        with client.websocket_connect(PATH, headers=LOCAL) as ws:
            auth(ws, token)
            assert ws.receive_json() == {"type": "ready"}
            ws.send_json({"type": "ping"})
            ws.send_json(packet)
            closed(ws, 1008)
    with client.websocket_connect(PATH, headers=LOCAL) as ws:
        auth(ws, signed(test_user["id"], 2))
        assert ws.receive_json() == {"type": "ready"}
        closed(ws, 4401)
    with ExitStack() as stack:
        sockets = []
        for i in range(6):
            ws = stack.enter_context(client.websocket_connect(PATH, headers=LOCAL))
            auth(ws, token)
            if i < 5:
                sockets.append(ws)
                assert ws.receive_json() == {"type": "ready"}
            else:
                closed(ws, 1013)
        for ws in sockets:
            ws.send_json({"type": "end"})
            closed(ws, 1008)
    assert token not in caplog.text
    assert not app.state.hub.clients and not app.state.hub.addresses


def test_hub_limits_and_slow_consumer():
    hub = Hub()
    hub.ready = True
    queues = []
    for i in range(3):
        assert hub.reserve("local")
        queues.append(hub.register(i + 1))
    slow, fast, other = queues
    for i in range(33):
        event = Created(message_id=i+1, sender_id=1, receiver_id=2)
        hub.dispatch(event)
        assert fast.get_nowait() == event and other.empty()
    assert slow.get_nowait() is None
    hub.offline()
    assert fast.get_nowait() is None and not hub.ready
    for _ in range(17):
        assert hub.reserve("local")
    assert not hub.reserve("local")
    for _ in range(15):
        assert hub.reserve("second")
    assert not hub.reserve("third")


def test_auth_deadline(client):
    with client.websocket_connect(PATH, headers=LOCAL) as ws:
        closed(ws, 1013)
    assert not app.state.hub.pending


def test_secure_transport_and_listener_outage(client, token, monkeypatch):
    monkeypatch.setattr(settings, "frontend_url", "https://emberlylife.net")
    monkeypatch.setattr(settings, "api_url", "https://api.emberlylife.net")
    with pytest.raises(WebSocketDisconnect), client.websocket_connect(PATH, headers=LOCAL):
        pytest.fail("unexpected plaintext upgrade")
    headers = {"Origin": "https://emberlylife.net"}
    with pytest.raises(WebSocketDisconnect), client.websocket_connect(PATH, headers=headers):
        pytest.fail("unexpected live plaintext upgrade")
    with pytest.raises(WebSocketDisconnect), client.websocket_connect("wss://testserver/ws/messages", headers=LOCAL):
        pytest.fail("unexpected live loopback origin")
    with client.websocket_connect("wss://testserver/ws/messages", headers=headers) as ws:
        auth(ws, token)
        assert ws.receive_json() == {"type": "ready"}
        client.portal.call(app.state.hub.offline)
        closed(ws, 1013)
    with client.websocket_connect("wss://testserver/ws/messages", headers=headers) as ws:
        auth(ws, token)
        closed(ws, 1013)
    assert client.get("/messages/conversations", headers={"Authorization": "Bearer " + token}).json() == []
