"""Opt-in local Chromium checks. Use the isolated database setup in BASELINE.md."""
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import subprocess
from threading import Event, Lock, Thread
from urllib.parse import urlsplit

import pytest

from app import models
from app.config import settings

ROOT = Path(__file__).resolve().parents[1] / "travelsocial"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


@pytest.mark.parametrize("width", [1280, 1024, 768, 430, 390, 360])
def test_browser(client, session, test_user, test_user2, tmp_path, width, monkeypatch):
    monkeypatch.setattr(settings, "allow_local_media", True)
    outbox = []
    monkeypatch.setattr("app.email_utils._deliver", outbox.append)
    user = session.get(models.User, test_user["id"])
    user.is_verified = True
    peer = session.get(models.User, test_user2["id"])
    peer.is_verified = True
    peer.username = 'traveler <img src=x onerror="window.injected=1">'
    peer.profile_picture = "javascript:alert(1)"
    remote = "https://res.cloudinary.com/x1x2g1sa/image/upload/v123/archive.jpg"
    session.add(models.Post(id=900, user_id=peer.id, title="Offline archive", content="Old trip",
                            image_url=remote, images=[models.PostImage(image_url=remote)]))
    session.add_all(models.Post(id=i, user_id=peer.id, title=f"Archive {i}", content=peer.username)
                    for i in range(890, 900))
    session.add(models.Message(sender_id=peer.id, receiver_id=user.id, content=peer.username))
    session.add(models.Notification(actor_id=peer.id, user_id=user.id, type="message"))
    session.commit()

    # Serialize TestClient calls because the per-test SQLAlchemy session is shared.
    lock, done = Lock(), Event()
    failures = []
    stale_config = Event()
    requests = []

    class Handler(SimpleHTTPRequestHandler):
        def __init__(self, *args):
            super().__init__(*args, directory=str(ROOT))

        def log_message(self, *args):
            pass

        def reply(self, data, mime, status=200):
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; img-src 'self' blob: data:; style-src 'self' 'unsafe-inline'")
            self.end_headers()
            self.wfile.write(data)

        def handle_request(self):
            requests.append(self.path.split("?")[0])
            if "token=" in self.path or "token=" in self.headers.get("Referer", ""):
                failures.append("Reset credential in request URL or referrer")
            if self.path.startswith("/__api/"):
                body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                headers = {key: self.headers[key] for key in ("Authorization", "Content-Type") if key in self.headers}
                with lock:
                    response = client.request(self.command, self.path[6:], headers=headers,
                                              content=body, follow_redirects=False)
                self.reply(response.content, "application/json", response.status_code)
            elif self.path == "/__result":
                result = self.rfile.read(int(self.headers["Content-Length"])).decode()
                if result != "passed":
                    failures.append(result)
                self.reply(b"ok", "text/plain")
                done.set()
            elif self.path == "/__viewport":
                # Desktop Chrome clamps small top-level windows to 500px.
                # An equal-origin frame gives the app the exact CSS viewport.
                frame = ('<!doctype html><link rel="icon" href="data:,"><style>body{margin:0}iframe{border:0}</style>'
                         f'<iframe width="{width}" height="820" src="/"></iframe>')
                self.reply(frame.encode(), "text/html; charset=utf-8")
            elif self.path == "/__open-mail":
                # Simulate the recipient opening the last captured reset email.
                link = next(line for line in outbox[-1]["text"].splitlines() if line.startswith("http"))
                url = urlsplit(link)
                if url.path != "/reset-password/" or url.query or not url.fragment.startswith("token="):
                    failures.append("Unexpected reset URL")
                    done.set()
                    return
                self.send_response(303)
                self.send_header("Location", url.path + "#" + url.fragment)
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
            elif self.path in ("/", "/reset-password/"):
                shell = (ROOT / self.path.strip("/") / "index.html").read_text()
                shell = shell.replace("<head>", f'<head><script src="/__smoke.js" data-width="{width}"></script>')
                self.reply(shell.encode(), "text/html; charset=utf-8")
            elif self.path == "/__smoke.js":
                self.reply(Path(__file__).with_suffix(".js").read_bytes(), "text/javascript")
            elif self.path.split("?")[0] == "/js/config.js":
                # Reproduce an older cached module lacking the localMode export once.
                if not stale_config.is_set():
                    stale_config.set()
                    self.reply(b"export function apiOrigin() {}", "text/javascript")
                    return
                config = (ROOT / "js/config.js").read_text()
                # Give only this isolated browser the ephemeral test server origin.
                config = config.replace("127.0.0.1:5500", f"127.0.0.1:{self.server.server_port}")
                self.reply(config.encode(), "text/javascript")
            else:
                super().do_GET()

        def send_error(self, code, *args):
            failures.append(f"Static HTTP error {code} at {self.path.split('?')[0]}")
            super().send_error(code, *args)

        do_GET = do_POST = do_DELETE = do_PUT = do_PATCH = handle_request

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        browser = subprocess.Popen([
            os.getenv("CHROME", CHROME), "--headless", "--disable-background-networking",
            "--proxy-server=http://127.0.0.1:1", "--proxy-bypass-list=127.0.0.1",
            "--no-first-run", "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
            "--user-data-dir=" + str(tmp_path), f"--window-size={width},900",
            f"http://127.0.0.1:{server.server_port}/__viewport"
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            assert done.wait(45), ("Browser timed out", requests[-6:])
            assert not failures, failures
            session.expire_all()
            archive = session.get(models.Post, 900)
            assert archive.image_url == archive.images[0].image_url == remote
        finally:
            browser.terminate()
            browser.wait(timeout=10)
            server.shutdown()
