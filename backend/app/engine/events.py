"""In-process async event hub and cooperative cancellation registry for executions."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from typing import Any
from uuid import UUID


class ExecutionEventBus:
    """Broadcasts live execution updates to SSE subscribers and tracks cancellations."""

    def __init__(self) -> None:
        self._subscribers: dict[UUID, set[asyncio.Queue[dict[str, Any]]]] = defaultdict(set)
        self._cancel_events: dict[UUID, asyncio.Event] = {}

    def subscribe(self, execution_id: UUID) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=200)
        self._subscribers[execution_id].add(queue)
        return queue

    def unsubscribe(
        self, execution_id: UUID, queue: asyncio.Queue[dict[str, Any]]
    ) -> None:
        subs = self._subscribers.get(execution_id)
        if not subs:
            return
        subs.discard(queue)
        if not subs:
            self._subscribers.pop(execution_id, None)

    async def publish(self, execution_id: UUID, event_type: str, data: dict[str, Any]) -> None:
        subs = list(self._subscribers.get(execution_id, ()))
        if not subs:
            return
        payload = {"event": event_type, "data": data}
        for queue in subs:
            if queue.full():
                try:
                    queue.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            try:
                queue.put_nowait(payload)
            except asyncio.QueueFull:
                pass

    def register_run(self, execution_id: UUID) -> asyncio.Event:
        event = asyncio.Event()
        self._cancel_events[execution_id] = event
        return event

    def request_cancel(self, execution_id: UUID) -> None:
        event = self._cancel_events.get(execution_id)
        if event is not None:
            event.set()

    def is_cancelled(self, execution_id: UUID) -> bool:
        event = self._cancel_events.get(execution_id)
        return bool(event and event.is_set())

    def clear_run(self, execution_id: UUID) -> None:
        self._cancel_events.pop(execution_id, None)


event_bus = ExecutionEventBus()
