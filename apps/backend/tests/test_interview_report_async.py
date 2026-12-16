# ruff: noqa: F811, E501
"""E3-B3.2 — La génération de rapport ne bloque plus la boucle d'événements.

La route est asynchrone (l'appel au modèle l'est), mais ses accès à la base sont synchrones : une
attente de verrou PostgreSQL gelait tout le processus. Les accès à la base d'une génération
s'exécutent maintenant dans le pool de threads, un thread à la fois pour la même session.
"""

import asyncio
import json
import threading
import time

import httpx
import pytest
from sqlalchemy import event

from app.core.db import get_session
from app.main import app
from app.services import interview_evaluation as service
from app.services.chat import LLMUnavailableError
from tests.test_interview_reports import URL, fake_agent, login, staff, world  # noqa: F401

HEARTBEAT = 0.05
MAX_LAG = 0.5  # seconds a healthy loop may be late; a blocked one is late by the whole wait


def client() -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


async def poll(predicate, timeout=5.0) -> None:
    deadline = time.monotonic() + timeout
    while not predicate():
        assert time.monotonic() < deadline, "condition not reached"
        await asyncio.sleep(0.02)


class Heartbeat:
    """Measures how late the event loop wakes up: a blocked loop shows the whole blocking time."""

    def __init__(self) -> None:
        self.max_lag = 0.0
        self._task: asyncio.Task | None = None

    async def _run(self) -> None:
        while True:
            start = time.monotonic()
            await asyncio.sleep(HEARTBEAT)
            self.max_lag = max(self.max_lag, time.monotonic() - start - HEARTBEAT)

    def __enter__(self) -> "Heartbeat":
        self._task = asyncio.get_running_loop().create_task(self._run())
        return self

    def __exit__(self, *exc) -> None:
        assert self._task is not None
        self._task.cancel()


def test_une_attente_de_verrou_ne_gele_pas_la_boucle(staff, world, monkeypatch) -> None:
    """Le verrou tardif simulé bloque son thread comme le ferait une attente PostgreSQL."""
    fake_agent(monkeypatch, notes=[8, 4, 6])
    entered, release = threading.Event(), threading.Event()
    original = service._require_active_consent

    def blocking(session, interview, *, lock):
        if lock:
            entered.set()
            release.wait(2.0)  # borné : une boucle gelée se libère seule après 2 s
        return original(session, interview, lock=lock)

    monkeypatch.setattr(service, "_require_active_consent", blocking)

    async def scenario() -> tuple[int, int, float]:
        async with client() as api:
            with Heartbeat() as beat:
                generation = asyncio.create_task(api.post(f"{URL}/{world['interview']}"))
                await poll(entered.is_set)
                other = await asyncio.wait_for(api.get("/api/v1/health"), 1.0)
                release.set()
                response = await generation
            return response.status_code, other.status_code, beat.max_lag

    status, other, lag = asyncio.run(scenario())
    assert (status, other) == (201, 200)
    assert lag < MAX_LAG, f"boucle bloquée {lag:.2f} s"


def test_un_appel_au_modele_lent_ne_gele_pas_la_boucle(staff, world, monkeypatch) -> None:
    state: dict = {}

    async def ask_model(settings, item) -> str:
        state["entered"] = True
        await state["release"].wait()
        return json.dumps({"criteres": [{"id": c["id"], "note": 5, "justification": "ok"} for c in item.criteria],
                           "point_fort": "x", "difficulte": "y", "fiable": True, "raison": ""})  # fmt: skip

    monkeypatch.setattr(service, "ask_model", ask_model)

    async def scenario() -> tuple[int, int, float]:
        state["release"] = asyncio.Event()
        async with client() as api:
            with Heartbeat() as beat:
                generation = asyncio.create_task(api.post(f"{URL}/{world['interview']}"))
                await poll(lambda: state.get("entered", False))
                other = await asyncio.wait_for(api.get("/api/v1/health"), 1.0)
                state["release"].set()
                response = await generation
            return response.status_code, other.status_code, beat.max_lag

    status, other, lag = asyncio.run(scenario())
    assert (status, other) == (201, 200) and lag < MAX_LAG


def test_les_acces_a_la_base_quittent_la_boucle_et_ne_se_chevauchent_pas(
    conn, staff, world, monkeypatch
) -> None:
    fake_agent(monkeypatch, notes=[8, 4, 6])
    loop_thread: list[int] = []
    statements: list[int] = []
    running, overlap = [0], [0]
    guard = threading.Lock()

    def before(*_args) -> None:
        with guard:
            running[0] += 1
            overlap[0] = max(overlap[0], running[0])
            statements.append(threading.get_ident())

    def after(*_args) -> None:
        with guard:
            running[0] -= 1

    event.listen(conn.engine, "before_cursor_execute", before)
    event.listen(conn.engine, "after_cursor_execute", after)

    async def scenario() -> int:
        loop_thread.append(threading.get_ident())
        async with client() as api:
            return (await api.post(f"{URL}/{world['interview']}")).status_code

    try:
        assert asyncio.run(scenario()) == 201
    finally:
        event.remove(conn.engine, "before_cursor_execute", before)
        event.remove(conn.engine, "after_cursor_execute", after)
    assert statements and loop_thread[0] not in statements  # aucune requête sur la boucle
    assert overlap[0] == 1  # une seule requête à la fois sur la session partagée


def test_une_panne_du_modele_annule_la_transaction(staff, world, monkeypatch) -> None:
    fake_agent(monkeypatch, error=LLMUnavailableError())
    session = app.dependency_overrides[get_session]()

    assert staff.post(f"{URL}/{world['interview']}").status_code == 503
    assert not session.in_transaction()


def test_une_annulation_pendant_le_modele_ne_laisse_aucune_transaction(
    staff, world, monkeypatch
) -> None:
    state: dict = {}

    async def ask_model(settings, item) -> str:
        state["entered"] = True
        await asyncio.sleep(30)
        return ""

    monkeypatch.setattr(service, "ask_model", ask_model)
    session = app.dependency_overrides[get_session]()

    async def scenario() -> None:
        async with client() as api:
            generation = asyncio.create_task(api.post(f"{URL}/{world['interview']}"))
            await poll(lambda: state.get("entered", False))
            generation.cancel()
            with pytest.raises(asyncio.CancelledError):
                await generation

    asyncio.run(scenario())
    assert not session.in_transaction()  # la lecture ouverte est annulée, aucun verrou ne reste
