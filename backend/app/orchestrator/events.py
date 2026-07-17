"""In-memory event bus: engine publishes, SSE endpoint drains per-run queues."""
import asyncio
import time
from dataclasses import dataclass, asdict
from typing import Any, Optional


@dataclass
class Event:
    type: str            # agent_started|agent_finished|decision|task_status|qa_verdict|reassignment|run_complete
    run_id: str
    ts: float
    agent: Optional[str] = None
    model: Optional[str] = None
    task_id: Optional[str] = None
    payload: Any = None

    def to_dict(self):
        return asdict(self)


class EventBus:
    """One queue per run_id so multiple demo runs (or reconnecting clients) don't cross-talk."""

    def __init__(self):
        self._queues: dict[str, list[asyncio.Queue]] = {}

    def subscribe(self, run_id: str) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue()
        self._queues.setdefault(run_id, []).append(q)
        return q

    def unsubscribe(self, run_id: str, q: asyncio.Queue):
        if run_id in self._queues and q in self._queues[run_id]:
            self._queues[run_id].remove(q)

    async def publish(self, event: Event):
        for q in self._queues.get(event.run_id, []):
            await q.put(event)


bus = EventBus()


async def emit(run_id: str, type: str, **kwargs):
    event = Event(type=type, run_id=run_id, ts=time.time(), **kwargs)
    await bus.publish(event)
    return event
