import asyncio
import json
from time import monotonic, time

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from .. import models, oauth2
from ..config import settings
from ..database import SessionLocal

router = APIRouter()
LOCAL_ORIGINS = {"http://localhost:5500", "http://127.0.0.1:5500"}
ORIGINS = LOCAL_ORIGINS | {"https://emberlylife.net", "https://www.emberlylife.net"}


def authenticate(token: str):
    user_id, expires = oauth2.access_claims(token, HTTPException(401))
    with SessionLocal() as db:
        if db.get(models.User, user_id) is None:
            raise HTTPException(401)
    return user_id, expires


async def frame(socket: WebSocket):
    packet = await socket.receive()
    if packet["type"] == "websocket.disconnect":
        raise WebSocketDisconnect()
    text = packet.get("text")
    if not text or len(text.encode()) > 4096:
        raise ValueError
    return json.loads(text)


async def heartbeat(socket: WebSocket):
    last = None
    while True:
        message = await asyncio.wait_for(frame(socket), timeout=90)
        now = monotonic()
        if message != {"type": "ping"} or (last is not None and now - last < 5):
            raise ValueError
        last = now


async def push(socket: WebSocket, queue):
    while True:
        event = await queue.get()
        if event is None:
            return
        await asyncio.wait_for(socket.send_json(event.model_dump()), timeout=5)


async def stream(socket: WebSocket, queue, lifetime: float):
    tasks = [asyncio.create_task(push(socket, queue)), asyncio.create_task(heartbeat(socket))]
    try:
        done, _ = await asyncio.wait(tasks, timeout=lifetime, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()
        return 1013 if done else 4401
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


@router.websocket("/ws/messages")
async def messages(socket: WebSocket):
    origins = socket.headers.getlist("origin")
    local = (settings.api_url in {"http://127.0.0.1:8000", "http://localhost:8000"}
             and socket.url.hostname in {"localhost", "127.0.0.1"})
    if (len(origins) != 1 or origins[0] not in ORIGINS or socket.url.query
            or (socket.url.scheme != "wss" and (not local or origins[0] not in LOCAL_ORIGINS))):
        await socket.close(code=1008)
        return

    hub = socket.app.state.hub
    address = socket.client.host if socket.client else "unknown"
    if not hub.reserve(address):
        await socket.close(code=1013)
        return
    queue = user_id = None
    code = 1013
    try:
        await socket.accept()
        auth = await asyncio.wait_for(frame(socket), timeout=5)
        if (not isinstance(auth, dict) or set(auth) != {"type", "token"}
                or auth["type"] != "auth" or not isinstance(auth["token"], str)):
            raise ValueError
        user_id, expires = await run_in_threadpool(authenticate, auth["token"])
        if expires <= time():
            raise HTTPException(401)
        queue = hub.register(user_id)
        if queue is not None:
            await socket.send_json({"type": "ready"})
            code = await stream(socket, queue, expires - time())
    except HTTPException:
        code = 4401
    except (ValueError, RecursionError):
        code = 1008
    except (TimeoutError, SQLAlchemyError):
        code = 1013
    except (WebSocketDisconnect, OSError):
        return
    finally:
        hub.release(address, user_id, queue)
    try:
        await socket.close(code=code)
    except (WebSocketDisconnect, OSError):
        pass
