"""In-process publish/subscribe between modules.

Handlers run right away, inside the publisher's transaction: if one raises, the
publisher rolls back, so the change and its side effects are saved together or not at all.
"""

from collections import defaultdict
from collections.abc import Callable
from typing import Any

from sqlalchemy.orm import Session

Handler = Callable[[Session, Any], None]

_handlers: dict[type, list[Handler]] = defaultdict(list)


def subscribe(event_type: type, handler: Handler) -> None:
    if handler not in _handlers[event_type]:
        _handlers[event_type].append(handler)


def unsubscribe(event_type: type, handler: Handler) -> None:
    if handler in _handlers[event_type]:
        _handlers[event_type].remove(handler)


def publish(db: Session, event: object) -> None:
    for handler in list(_handlers[type(event)]):
        handler(db, event)
