import asyncio
import logging

import psycopg
from pydantic import ValidationError

from ..config import settings
from .events import CHANNEL, event_type
from .hub import Hub

log = logging.getLogger(__name__)


async def listen(hub: Hub):
    delay = 1
    while True:
        try:
            async with await psycopg.AsyncConnection.connect(
                host=settings.database_hostname, port=settings.database_port,
                dbname=settings.database_name, user=settings.database_username,
                password=settings.database_password, autocommit=True,
                connect_timeout=5, application_name="vortex_messages_listener",
            ) as conn:
                await conn.execute(f"LISTEN {CHANNEL}")
                hub.ready = True
                delay = 1
                while True:
                    async for notification in conn.notifies(timeout=15):
                        try:
                            event = event_type.validate_json(notification.payload)
                        except ValidationError:
                            continue
                        hub.dispatch(event)
                    # Detect half-open connections even on a quiet database.
                    await asyncio.wait_for(conn.execute("SELECT 1"), timeout=5)
        except (psycopg.Error, OSError, TimeoutError):
            log.warning("Messaging listener unavailable. Retrying.")
        finally:
            hub.offline()
        await asyncio.sleep(delay)
        delay = min(30, delay * 2)
