"""Build the pytest target from explicit process variables only."""
import os
import re

from sqlalchemy import URL


def test_database_url() -> URL:
    host = os.getenv("DATABASE_HOSTNAME")
    port = os.getenv("DATABASE_PORT", "")
    name = os.getenv("DATABASE_NAME", "")
    if (
        host not in {"127.0.0.1", "localhost"}
        or port not in {"5432", "5433", "55487"}
        or not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]{0,57}", name)
        or name.endswith("_test")
        or not os.getenv("DATABASE_USERNAME")
        or "DATABASE_PASSWORD" not in os.environ
    ):
        raise RuntimeError("Set explicit local test DB variables. See BASELINE.md.")
    return URL.create(
        "postgresql",
        username=os.environ["DATABASE_USERNAME"],
        password=os.environ["DATABASE_PASSWORD"],
        host="127.0.0.1",
        port=int(port),
        database=f"{name}_test",
    )
