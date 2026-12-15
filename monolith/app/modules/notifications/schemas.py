import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.common.pagination import Page


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    application_id: uuid.UUID | None
    message: str
    status: str | None
    reason: str | None
    created_at: datetime
    read_at: datetime | None


class NotificationPage(Page[NotificationOut]):
    unread: int
