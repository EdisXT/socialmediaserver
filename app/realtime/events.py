"""Only small, typed invalidations cross the database notification channel."""
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter
from sqlalchemy import text
from sqlalchemy.orm import Session

CHANNEL = "vortex_messages_v1"
Id = Annotated[int, Field(strict=True, gt=0, le=2**31 - 1)]


class Created(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["message.created"] = "message.created"
    message_id: Id
    sender_id: Id
    receiver_id: Id

    @property
    def participants(self):
        return self.sender_id, self.receiver_id


class Read(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["message.read"] = "message.read"
    reader_id: Id
    peer_id: Id
    through_message_id: Id

    @property
    def participants(self):
        return self.reader_id, self.peer_id


event_type = TypeAdapter(Annotated[Created | Read, Field(discriminator="type")])


def publish(db: Session, event: Created | Read) -> None:
    # PostgreSQL delivers only if the surrounding transaction commits.
    db.execute(text("SELECT pg_notify(:channel, :payload)"),
               {"channel": CHANNEL, "payload": event.model_dump_json()})
