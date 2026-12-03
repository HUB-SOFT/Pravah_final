"""In-process event bus powering the live "publishing" feed in the UI.

The scheduler publishes events from a worker thread; subscribers are
``asyncio.Queue`` objects owned by Server-Sent-Events responses. Delivery is
best-effort and never blocks a publish.
"""
from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from typing import Any


class EventBus:
    def __init__(self) -> None:
        self._subscribers: set[asyncio.Queue] = set()
        self._loop: asyncio.AbstractEventLoop | None = None

    def bind(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def subscribe(self) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue(maxsize=100)
        self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue) -> None:
        self._subscribers.discard(queue)

    def publish(self, event: str, payload: dict[str, Any] | None = None) -> None:
        """Broadcast from any thread without raising into the caller."""
        message = {
            "event": event,
            "at": datetime.now(timezone.utc).isoformat(),
            **(payload or {}),
        }
        for queue in list(self._subscribers):
            try:
                if self._loop and self._loop.is_running():
                    self._loop.call_soon_threadsafe(self._push, queue, message)
                else:
                    self._push(queue, message)
            except Exception:
                continue

    @staticmethod
    def _push(queue: asyncio.Queue, message: dict) -> None:
        try:
            queue.put_nowait(message)
        except asyncio.QueueFull:
            pass  # a slow client misses events rather than stalling the publisher

    @staticmethod
    def format_sse(message: dict) -> str:
        return f"event: {message.get('event', 'message')}\ndata: {json.dumps(message)}\n\n"


bus = EventBus()
