"""T07 — Request limits over a sliding minute, kept in memory (one backend process, no Redis).

Each request is counted per caller and against a global ceiling: the client address comes from
the proxy headers and can be forged, the ceiling cannot. Behind several processes, each one
counts on its own.
"""

import math
import time
from collections import deque
from threading import Lock
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status

from app.api.security import PrincipalDep
from app.api.visitor import ChatOwnerDep
from app.core.config import Settings, get_settings
from app.schemas.auth import LoginIn

WINDOW_SECONDS = 60
MAX_KEYS = 10_000  # beyond it, idle keys are forgotten


class SlidingWindow:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = {}
        self._lock = Lock()

    def retry_after(self, quotas: list[tuple[str, int]], now: float) -> int | None:
        """Counts the request against every quota, or returns the seconds to wait."""
        with self._lock:
            if len(self._hits) > MAX_KEYS:
                self._hits = {
                    k: v for k, v in self._hits.items() if v and v[-1] > now - WINDOW_SECONDS
                }
            queues = []
            for key, limit in quotas:
                queue = self._hits.setdefault(key, deque())
                while queue and queue[0] <= now - WINDOW_SECONDS:
                    queue.popleft()
                if len(queue) >= limit:
                    oldest = queue[0] if queue else now
                    return max(1, math.ceil(oldest + WINDOW_SECONDS - now))
                queues.append(queue)
            for queue in queues:
                queue.append(now)
            return None

    def clear(self) -> None:
        with self._lock:
            self._hits.clear()


window = SlidingWindow()
SettingsDep = Annotated[Settings, Depends(get_settings)]


def _enforce(quotas: list[tuple[str, int]]) -> None:
    wait = window.retry_after(quotas, time.monotonic())
    if wait is not None:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Trop de requêtes. Réessayez dans un instant.",
            headers={"Retry-After": str(wait)},
        )


def _address(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def limit_sessions(request: Request, settings: SettingsDep) -> None:
    _enforce(
        [
            (f"sessions:ip:{_address(request)}", settings.rate_limit_sessions_per_ip),
            ("sessions", settings.rate_limit_sessions_global),
        ]
    )


def limit_chat(request: Request, settings: SettingsDep, visitor: ChatOwnerDep) -> None:
    _enforce(
        [
            (f"chat:session:{visitor.id}", settings.rate_limit_chat_per_session),
            (f"chat:ip:{_address(request)}", settings.rate_limit_chat_per_ip),
            ("chat", settings.rate_limit_chat_global),
        ]
    )


def limit_login(request: Request, payload: LoginIn, settings: SettingsDep) -> None:
    """The account limit holds against a forged address; it can delay its owner by a minute."""
    _enforce(
        [
            (f"login:ip:{_address(request)}", settings.rate_limit_login_per_ip),
            (f"login:account:{payload.email.lower()}", settings.rate_limit_login_per_account),
        ]
    )


def limit_consent_withdrawal(
    request: Request, settings: SettingsDep, principal: PrincipalDep
) -> None:
    """Every try counts, a wrong password included: the password is asked again here."""
    _enforce(
        [
            (f"consent:user:{principal.user_id}", settings.rate_limit_login_per_account),
            (f"consent:ip:{_address(request)}", settings.rate_limit_login_per_ip),
        ]
    )


def limit_register(request: Request, settings: SettingsDep) -> None:
    """SA-84 — account creation: counted per address, with the same ceiling as a login."""
    _enforce([(f"register:ip:{_address(request)}", settings.rate_limit_login_per_ip)])
