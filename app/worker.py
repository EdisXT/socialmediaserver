"""Transport bounds for the existing systemd Gunicorn installation."""
from uvicorn.workers import UvicornWorker


class VortexWorker(UvicornWorker):
    CONFIG_KWARGS = {
        **UvicornWorker.CONFIG_KWARGS,
        "ws": "websockets",
        "ws_max_size": 4096,
        "ws_max_queue": 8,
        "ws_per_message_deflate": False,
        "access_log": False,
    }
