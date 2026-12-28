"""Opt-in Docker Desktop check with an already cached Nginx image and local TLS."""
from contextlib import contextmanager, ExitStack
import base64
import json
import secrets
from pathlib import Path
import ssl
import subprocess
import time

import httpx
from websockets.sync.client import connect

from live_messaging import cluster, HOST, login, ORIGIN, port, ROOT, worker


@contextmanager
def proxy(upstream, number):
    # Only the generated files and public static tree are visible to Nginx.
    folder = Path.cwd() / "proxy"
    folder.mkdir()
    certificate = folder / "cert.pem"
    (folder / "tls.cnf").write_text("""[req]
prompt = no
distinguished_name = dn
x509_extensions = ext
[dn]
CN = localhost
[ext]
subjectAltName = IP:127.0.0.1
""")
    subprocess.run(["openssl", "req", "-x509", "-nodes", "-newkey", "rsa:2048", "-days", "1",
                    "-config", folder / "tls.cnf", "-keyout", folder / "key.pem", "-out", certificate],
                   check=True, stderr=subprocess.DEVNULL)
    template = (ROOT / "nginx").read_text()
    tls = """listen 8443 ssl;
    ssl_certificate /etc/nginx/conf.d/cert.pem;
    ssl_certificate_key /etc/nginx/conf.d/key.pem;
    location /static/ { alias /srv/; }"""
    config = template.replace("listen 127.0.0.1:8080;", tls).replace(
        "127.0.0.1:8000", f"host.docker.internal:{upstream}")
    # A non-loopback Host requires the ASGI scheme to be wss. This makes
    # the success check exercise X-Forwarded-Proto on the actual upgrade.
    config = config.replace("Host $host;", "Host proxy.test;")
    (folder / "default.conf").write_text(config)
    docker = ["docker", "--context", "desktop-linux"]
    container = subprocess.check_output([
        *docker, "run", "--pull=never", "-d", "--rm",
        "-p", f"{HOST}:{number}:8443", "-v", f"{folder}:/etc/nginx/conf.d:ro",
        "-v", f"{ROOT / 'travelsocial'}:/srv:ro", "nginx:latest",
    ], text=True).strip()
    try:
        subprocess.run([*docker, "exec", container, "nginx", "-t"], check=True)
        tls_context = ssl.create_default_context(cafile=str(certificate))
        with httpx.Client(base_url=f"https://{HOST}:{number}", verify=tls_context, trust_env=False) as client:
            for _ in range(50):
                try:
                    response = client.get("/")
                    assert response.status_code == 200, response.status_code
                    break
                except httpx.TransportError:
                    time.sleep(.1)
            else:
                raise TimeoutError("proxy startup")
            yield client, tls_context
    finally:
        subprocess.run([*docker, "stop", container], check=True, stdout=subprocess.DEVNULL)


def verify():
    upstream, number = port(), port()
    with cluster(), worker(upstream), proxy(upstream, number) as (client, tls_context):
        root = ROOT / "travelsocial"
        assets = [p for p in root.rglob("*") if p.suffix in {".html", ".js", ".css", ".jpg", ".png"}]
        for path in assets:
            response = client.get("/static/" + path.relative_to(root).as_posix() + "?v=08-profile")
            assert response.status_code == 200 and response.content == path.read_bytes(), path
            mime = response.headers["content-type"]
            assert {".html": "text/html", ".js": "javascript", ".css": "text/css", ".jpg": "image/jpeg", ".png": "image/png"}[path.suffix] in mime
        print(len(assets), "HTTPS assets including all nine fragments passed")
        a, b = login(client, "a"), login(client, "b")
        url = f"wss://{HOST}:{number}/ws/messages"
        for suffix, origin, status in [("", "https://other.invalid", 403), ("?invalid=1", ORIGIN, 400)]:
            # These are HTTP responses before the upgrade. Check them as
            # HTTP, avoiding a TLS close race in the sync WebSocket client.
            response = client.get("/ws/messages" + suffix, headers={
                "Connection": "Upgrade", "Upgrade": "websocket", "Origin": origin,
                "Sec-WebSocket-Version": "13",
                "Sec-WebSocket-Key": base64.b64encode(secrets.token_bytes(16)).decode(),
            })
            assert response.status_code == status, response.status_code
        with connect(url, origin=ORIGIN, ssl=tls_context, proxy=None, ping_interval=None) as websocket:
            websocket.send(json.dumps({"type": "auth", "token": b}))
            assert json.loads(websocket.recv(timeout=5)) == {"type": "ready"}
            sent = client.post("/messages/", headers={"Authorization": "Bearer " + a},
                               json={"receiver_id": 2, "content": "proxy check"})
            assert sent.status_code == 201
            assert json.loads(websocket.recv(timeout=5))["message_id"] == sent.json()["id"]
        with ExitStack() as sockets:
            for token in (a, b, login(client, "c"), login(client, "d")):
                for _ in range(5):
                    # Stay below handshake limits while filling the shared connection zone.
                    time.sleep(1.05)
                    ws = sockets.enter_context(connect(url, origin=ORIGIN, ssl=tls_context, proxy=None, ping_interval=None))
                    ws.send(json.dumps({"type": "auth", "token": token}))
                    assert json.loads(ws.recv(timeout=5)) == {"type": "ready"}
            assert client.get("/ws/messages").status_code == 429
        print("20 simultaneous sockets passed, 21st request rejected")
        assert 429 in [client.post("/login", data={}).status_code for _ in range(10)]
        assert 429 in [client.get("/ws/messages").status_code for _ in range(16)]
        print("WSS first-frame authentication, private delivery, origin/query rejection and proxy limits passed")


if __name__ == "__main__":
    verify()
