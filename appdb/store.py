"""Access to the app database (PostgreSQL via psycopg 3)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

SCHEMA_SQL = Path(__file__).with_name("schema.sql")
DEFAULT_URL = "postgresql://app:app@localhost:5433/app"


def connect(url: str | None = None, schema: str | None = None) -> psycopg.Connection:
    """Autocommit connection returning dict rows. `schema` isolates tests in their own schema."""
    conn = psycopg.connect(
        url or os.environ.get("APP_DB_URL", DEFAULT_URL),
        autocommit=True,
        row_factory=dict_row,
        connect_timeout=3,
    )
    if schema:
        conn.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
        conn.execute(f'SET search_path TO "{schema}"')
    return conn


def init_schema(conn: psycopg.Connection) -> None:
    conn.execute(SCHEMA_SQL.read_text(encoding="utf-8"))


# ---- events ---------------------------------------------------------------------------


def insert_event(
    conn: psycopg.Connection,
    *,
    case_id: str,
    type: str,
    source: str,
    message: str,
    payload: dict[str, Any],
) -> int:
    row = conn.execute(
        """INSERT INTO exception_events (case_id, type, source, message, payload)
           VALUES (%s, %s, %s, %s, %s) RETURNING id""",
        (case_id, type, source, message, Jsonb(payload)),
    ).fetchone()
    return row["id"]


def insert_label(
    conn: psycopg.Connection, event_id: int, scenario: dict[str, Any], label: dict[str, Any]
) -> None:
    conn.execute(
        "INSERT INTO scenario_labels (event_id, scenario, label) VALUES (%s, %s, %s)",
        (event_id, Jsonb(scenario), Jsonb(label)),
    )


def claim_next_event(conn: psycopg.Connection) -> dict[str, Any] | None:
    """Atomically take the oldest pending event (safe with several workers).
    Returns only what the agent may see: never the label."""
    return conn.execute(
        """UPDATE exception_events SET status = 'processing'
           WHERE id = (SELECT id FROM exception_events WHERE status = 'pending'
                       ORDER BY id FOR UPDATE SKIP LOCKED LIMIT 1)
           RETURNING id, case_id, type, source, message, payload, created_at"""
    ).fetchone()


def set_event_status(conn: psycopg.Connection, event_id: int, status: str) -> None:
    conn.execute("UPDATE exception_events SET status = %s WHERE id = %s", (status, event_id))


# ---- proposals ------------------------------------------------------------------------


def insert_proposal(conn: psycopg.Connection, **fields: Any) -> int:
    cols = list(fields)
    vals = [Jsonb(v) if isinstance(v, (dict, list)) else v for v in fields.values()]
    row = conn.execute(
        f"INSERT INTO proposals ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))}) "
        "RETURNING id",
        vals,
    ).fetchone()
    return row["id"]


def update_proposal(conn: psycopg.Connection, proposal_id: int, **fields: Any) -> None:
    sets = ", ".join(f"{k} = %s" for k in fields)
    vals = [Jsonb(v) if isinstance(v, (dict, list)) else v for v in fields.values()]
    conn.execute(f"UPDATE proposals SET {sets} WHERE id = %s", [*vals, proposal_id])


def get_proposal(conn: psycopg.Connection, proposal_id: int) -> dict[str, Any] | None:
    return conn.execute("SELECT * FROM proposals WHERE id = %s", (proposal_id,)).fetchone()


# ---- audit ----------------------------------------------------------------------------


def audit(
    conn: psycopg.Connection,
    step: str,
    actor: str,
    *,
    event_id: int | None = None,
    proposal_id: int | None = None,
    detail: dict[str, Any] | None = None,
) -> None:
    conn.execute(
        """INSERT INTO audit_log (event_id, proposal_id, actor, step, detail)
           VALUES (%s, %s, %s, %s, %s)""",
        (event_id, proposal_id, actor, step, Jsonb(detail or {})),
    )
