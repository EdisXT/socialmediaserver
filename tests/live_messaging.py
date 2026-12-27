"""Opt-in integration runner. Creates its own local cluster, never uses .env."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import time

import httpx
from websockets.sync.client import connect
from websockets.exceptions import ConnectionClosed

ROOT = Path(__file__).resolve().parents[1]
HOST = "127.0.0.1"
ORIGIN = "http://127.0.0.1:5500"


def port():
    with socket.socket() as sock:
        sock.bind((HOST, 0))
        return sock.getsockname()[1]


def serve(number):
    # Serve the unchanged browser modules on each test worker. Only this
    # runner allows the ephemeral origin, without opening any production host.
    if (os.getenv("DATABASE_HOSTNAME") != HOST or os.getenv("DATABASE_NAME") != "live_test"
            or not Path("pg/postmaster.pid").exists() or not Path.cwd().name.startswith("vortex-live-")):
        raise RuntimeError("Run the disposable cluster harness first")
    import uvicorn
    from fastapi.responses import Response
    from fastapi.staticfiles import StaticFiles
    from app.main import app
    from app.config import LOCAL_ORIGINS

    origin = f"http://{HOST}:{number}"
    LOCAL_ORIGINS.add(origin)
    root = ROOT / "travelsocial"

    @app.get("/js/config.js")
    def config():
        source = (root / "js/config.js").read_text()
        return Response(source.replace(ORIGIN, origin).replace("http://127.0.0.1:8000", origin),
                        media_type="text/javascript")

    app.mount("/", StaticFiles(directory=root))
    uvicorn.run(app, host=HOST, port=number, log_level="warning", access_log=False,
                ws="websockets", ws_max_size=4096, ws_max_queue=8, ws_per_message_deflate=False)


@contextmanager
def cluster(*, seed=True):
    # Keep generated state under a fresh private directory even on failure.
    work = Path(tempfile.mkdtemp(prefix="vortex-live-", dir="/tmp"))
    os.chdir(work)
    db_port = port()
    password = secrets.token_hex(18)
    os.environ.update(DATABASE_HOSTNAME=HOST, DATABASE_PORT=str(db_port), DATABASE_NAME="live_test",
                      DATABASE_USERNAME="live_test", DATABASE_PASSWORD=password, SECRET_KEY=secrets.token_hex(32),
                      ALGORITHM="HS256", ACCESS_TOKEN_EXPIRE_MINUTES="30", RESEND_API_KEY="disabled",
                      EMAIL_USERNAME="test", EMAIL_PASSWORD="test", FRONTEND_URL=ORIGIN,
                      API_URL="http://127.0.0.1:8000", PYTHONPATH=str(ROOT),
                      REQUIRE_LIVE_SETTINGS="false", ALLOW_LOCAL_MEDIA="false")
    sys.path.insert(0, str(ROOT))
    for key in list(os.environ):
        if key.startswith("PG"):
            del os.environ[key]
    subprocess.run(["initdb", "-D", "pg", "-U", "live_test", "-A", "scram-sha-256", "--pwfile=/dev/stdin"],
                   input=password+"\n", text=True, check=True, stdout=subprocess.DEVNULL)

    def control(action):
        subprocess.run(["pg_ctl", "-D", "pg", "-l", "server.log", "-o",
                        f"-p {db_port} -h {HOST} -k {work}", "-w", action], check=True, stdout=subprocess.DEVNULL)

    control("start")
    try:
        subprocess.run(["createdb", "-h", HOST, "-p", str(db_port), "-U", "live_test", "live_test"],
                       check=True, env={**os.environ, "PGPASSWORD": password})
        if not seed:
            yield control
            return
        from app import database, models, utils
        assert database.engine.url.host == HOST and database.engine.url.port == db_port
        database.Base.metadata.create_all(database.engine)
        with database.SessionLocal.begin() as db:
            hashed = utils.hash("synthetic-pass")
            for name in "abcd":
                db.add(models.User(email=f"{name}@example.com", username=f"traveler-{name}",
                                   is_verified=True, password=hashed))
        yield control
    finally:
        control("stop")


@contextmanager
def worker(number):
    process = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "worker", str(number)])
    try:
        with httpx.Client(base_url=f"http://{HOST}:{number}", trust_env=False) as client:
            for _ in range(150):
                if process.poll() is not None:
                    raise RuntimeError("worker failed")
                try:
                    if client.get("/").status_code == 200:
                        break
                except httpx.TransportError:
                    pass
                time.sleep(.1)
            else:
                raise TimeoutError("worker startup")
            yield client
    finally:
        process.terminate()
        process.wait(timeout=15)


def login(client, name):
    response = client.post("/login", data={"username": f"{name}@example.com", "password": "synthetic-pass"})
    assert response.status_code == 200
    return response.json()["access_token"]


def subscribe(stack, number, token):
    for _ in range(40):
        ws = stack.enter_context(connect(f"ws://{HOST}:{number}/ws/messages", origin=ORIGIN, proxy=None))
        ws.send(json.dumps({"type": "auth", "token": token}))
        try:
            assert json.loads(ws.recv(timeout=3)) == {"type": "ready"}
            return ws
        except ConnectionClosed as error:
            if not error.rcvd or error.rcvd.code != 1013:
                raise
            time.sleep(.2)
    raise TimeoutError("listener not ready")


def quiet(ws):
    try:
        ws.recv(timeout=.2)
    except TimeoutError:
        return
    raise AssertionError("unexpected private event")


def validate(control, left, right):
    from app import database, models, oauth2
    from app.realtime.events import Created, publish

    with worker(left) as one, worker(right) as two, ExitStack() as stack:
        a, b, c = [login(one, name) for name in "abc"]
        one.headers["Authorization"] = "Bearer " + b
        two.headers["Authorization"] = "Bearer " + a
        tabs = [subscribe(stack, left, a), subscribe(stack, right, a), subscribe(stack, right, b)]
        outside = subscribe(stack, left, c)
        with database.SessionLocal() as db:
            db.add_all([models.Message(sender_id=1, receiver_id=2, content="never committed"),
                        models.Notification(user_id=2, actor_id=1, type="message")])
            db.flush()
            publish(db, Created(message_id=1, sender_id=1, receiver_id=2))
            db.rollback()
        quiet(tabs[0])
        assert one.get("/messages/conversations").json() == []
        for client, sender, receiver in [(two, 1, 2), (one, 2, 1)]:
            start = time.perf_counter()
            response = client.post("/messages/", json={"receiver_id": receiver, "content": "hello"})
            assert response.status_code == 201
            key = response.json()["id"]
            for ws in tabs:
                assert json.loads(ws.recv(timeout=3)) == dict(type="message.created", message_id=key,
                                                             sender_id=sender, receiver_id=receiver)
            print("POST start to all three sockets (ms)", round(1000*(time.perf_counter()-start), 1))
            reader = one if receiver == 2 else two
            assert reader.post(f"/messages/{sender}/read", json={"through_message_id": key}).status_code == 204
            for ws in tabs:
                assert json.loads(ws.recv(timeout=3)) == dict(type="message.read", through_message_id=key,
                                                             reader_id=receiver, peer_id=sender)
            assert reader.get("/notifications/unread-count").json()["unread_count"] == 1
            quiet(outside)
        control("restart")
        for ws in tabs:
            try:
                ws.recv(timeout=8)
            except ConnectionClosed:
                continue
            raise AssertionError("listener outage left stale socket")
        database.engine.dispose()
        restored = subscribe(stack, left, b)
        assert len(one.get("/messages/1?mark_read=false").json()["messages"]) == 2
        assert two.post("/messages/", json={"receiver_id": 2, "content": "recovered"}).status_code == 201
        assert json.loads(restored.recv(timeout=3))["type"] == "message.created"
        print("Rollback, privacy, two workers, PostgreSQL restart and reconciliation passed")

    # Send with the other worker offline. Its replacement must see the original
    # history and the gap, then deliver new events to both sides again.
    with worker(right) as api, ExitStack() as active:
        api.headers["Authorization"] = "Bearer " + a
        online = subscribe(active, right, a)
        with worker(left), ExitStack() as old:
            subscribe(old, left, b)
        assert api.post("/messages/", json={"receiver_id": 2, "content": "worker gap"}).status_code == 201
        gap = json.loads(online.recv(timeout=3))["message_id"]
        with worker(left) as replacement, ExitStack() as fresh:
            replacement.headers["Authorization"] = "Bearer " + b
            back = subscribe(fresh, left, b)
            history = replacement.get("/messages/1?mark_read=false").json()
            assert history["messages"][-1]["id"] == gap
            assert api.post("/messages/", json={"receiver_id": 2, "content": "worker online"}).status_code == 201
            assert back.recv(timeout=3) == online.recv(timeout=3)
            fresh.close()
            active.close()
            print("Worker restart, missed history and resumed delivery passed")
            subprocess.run(["node", str(ROOT / "tests/live_browser.cjs"), str(left), str(right)],
                           check=True, timeout=120)
            # Race the final quota slots on different workers for a fresh sender.
            headers = {"Authorization": "Bearer " + login(api, "d")}

            def attempt(i):
                client = api if i % 2 else replacement
                return client.post("/messages/", headers=headers,
                                   json={"receiver_id": 3, "content": "rate check"}).status_code

            with ThreadPoolExecutor(max_workers=6) as pool:
                codes = list(pool.map(attempt, range(32)))
            assert codes.count(201) == 30 and codes.count(429) == 2
            assert api.get("/notifications/unread-count",
                           headers={"Authorization": "Bearer " + c}).json()["unread_count"] == 30
            print("Cross-worker send quota and notification totals passed")

            # One synthetic link, two independent workers. A row lock must
            # invalidate the losing request even when both start together.
            with database.SessionLocal() as db:
                link = oauth2.create_password_reset_token(4, db.get(models.User, 4).password)

            def redeem(client):
                return client.post("/reset-password",
                                   json={"token": link, "new_password": "temporary-test-password"}).status_code

            with ThreadPoolExecutor(max_workers=2) as pool:
                assert sorted(pool.map(redeem, (api, replacement))) == [200, 400]
            print("Concurrent password reset across two workers passed")

            # Match the service's worker count without requiring Gunicorn locally.
            third, fourth = port(), port()
            with worker(third), worker(fourth) as sender, ExitStack() as sockets:
                receivers = [subscribe(sockets, number, a) for number in (left, right, third, fourth)]
                with database.engine.connect() as db:
                    listeners = db.exec_driver_sql(
                        "SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() "
                        "AND application_name='vortex_messages_listener'"
                    ).scalar_one()
                    assert listeners == 4
                    print("Dedicated listeners", listeners, "local max_connections",
                          db.exec_driver_sql("SHOW max_connections").scalar_one())
                result = sender.post("/messages/", headers={"Authorization": "Bearer " + b},
                                     json={"receiver_id": 1, "content": "four workers"})
                assert result.status_code == 201
                for ws in receivers:
                    assert json.loads(ws.recv(timeout=3))["message_id"] == result.json()["id"]
                print("Four-process delivery passed")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "worker":
        serve(int(sys.argv[2]))
    elif len(sys.argv) == 1:
        with cluster() as control:
            validate(control, port(), port())
