"""T14 — One generation at a time on a 6 GB card, with a short bounded queue.

Ollama would queue by itself without limit or feedback. In memory: one backend process.
"""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from app.core.config import Settings


class Busy(Exception):
    """The queue is full, or the wait was too long."""


class LLMGate:
    def __init__(self) -> None:
        self._loop: asyncio.AbstractEventLoop | None = None
        self._slots = asyncio.Semaphore(1)
        self._waiting = 0

    def _bind(self, settings: Settings) -> None:
        loop = asyncio.get_running_loop()
        if loop is not self._loop:  # asyncio objects belong to one event loop
            self._loop = loop
            self._slots = asyncio.Semaphore(settings.llm_max_concurrent)
            self._waiting = 0

    def busy(self, settings: Settings) -> bool:
        self._bind(settings)
        return self._slots.locked()

    @asynccontextmanager
    async def slot(self, settings: Settings) -> AsyncIterator[None]:
        if self.busy(settings) and self._waiting >= settings.llm_max_queue:
            raise Busy
        self._waiting += 1
        try:
            await asyncio.wait_for(self._slots.acquire(), settings.llm_queue_timeout_seconds)
        except TimeoutError as exc:
            raise Busy from exc
        finally:
            self._waiting -= 1
        try:
            yield
        finally:
            self._slots.release()


gate = LLMGate()
