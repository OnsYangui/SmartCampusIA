"""Rows shared by the catalogue tests."""

import uuid
from datetime import date, timedelta
from typing import Any

from sqlalchemy import Connection, text

UNKNOWN_ID = "00000000-0000-0000-0000-000000000000"
CATALOG_ENTRIES = {"programs", "program_specialties", "subjects"}


def open_campaign(conn: Connection, institution: uuid.UUID) -> uuid.UUID:
    """An admission campaign that accepts submissions today (open, window around today)."""
    today = date.today()
    return insert(
        conn,
        "admission_campaigns",
        institution_id=institution,
        name="Admissions test",
        academic_year="2026-2027",
        starts_on=today - timedelta(days=30),
        ends_on=today + timedelta(days=300),
        status="open",
    )


def insert(conn: Connection, table: str, **values: Any) -> uuid.UUID:
    if table == "documents":  # tests mean a published document unless they say otherwise
        values = {"review_state": "published", "review_basis": "admin"} | values
        if values["review_state"] == "published":
            values = {"published_version": values.get("version") or 1} | values
    if table in CATALOG_ENTRIES:  # SA-96: an active entry is published unless the test says so
        status = "published" if values.get("is_active", True) else "archived"
        values = {"status": status, "valid_from": date(2020, 1, 1)} | values
    columns = ", ".join(values)
    params = ", ".join(f":{name}" for name in values)
    return conn.execute(
        text(f"INSERT INTO {table} ({columns}) VALUES ({params}) RETURNING id"), values
    ).scalar_one()


def new_program(conn: Connection, institution: uuid.UUID, code: str, **values: Any) -> uuid.UUID:
    defaults = {"name": f"Formation {code}", "type": "licence", "duration_years": 3}
    return insert(conn, "programs", institution_id=institution, code=code, **defaults | values)
