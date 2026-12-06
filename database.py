"""SQLite access for API cache and saved meal plans."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Generator

from config import Config

_SCHEMA = """
CREATE TABLE IF NOT EXISTS api_cache (
    cache_key TEXT PRIMARY KEY,
    response_json TEXT NOT NULL,
    fetched_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS saved_plans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT,
    constraints_json TEXT NOT NULL,
    plan_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_fetched_at(fetched_at: str) -> datetime:
    return datetime.fromisoformat(fetched_at)


def init_db(db_path: Path | None = None) -> None:
    path = db_path or Config.DATABASE_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    with get_connection(path) as conn:
        conn.executescript(_SCHEMA)
        conn.commit()


@contextmanager
def get_connection(db_path: Path | None = None) -> Generator[sqlite3.Connection, None, None]:
    path = db_path or Config.DATABASE_PATH
    conn = sqlite3.connect(path)
    try:
        yield conn
    finally:
        conn.close()


def cache_get_entry(
    cache_key: str, db_path: Path | None = None
) -> tuple[str, str] | None:
    """Return (response_json, fetched_at) for cache_key, or None if missing."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT response_json, fetched_at FROM api_cache WHERE cache_key = ?",
            (cache_key,),
        ).fetchone()
    if row is None:
        return None
    return row[0], row[1]


def cache_set(cache_key: str, response_json: str, db_path: Path | None = None) -> None:
    """Insert or replace a cached API response."""
    fetched_at = _utc_now_iso()
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO api_cache (cache_key, response_json, fetched_at)
            VALUES (?, ?, ?)
            ON CONFLICT(cache_key) DO UPDATE SET
                response_json = excluded.response_json,
                fetched_at = excluded.fetched_at
            """,
            (cache_key, response_json, fetched_at),
        )
        conn.commit()


def cache_age_seconds(fetched_at: str) -> float:
    """Seconds since cached_at was recorded (UTC)."""
    then = _parse_fetched_at(fetched_at)
    if then.tzinfo is None:
        then = then.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - then).total_seconds()


def cache_is_fresh(fetched_at: str, max_age_seconds: int) -> bool:
    return cache_age_seconds(fetched_at) <= max_age_seconds


def cache_get_fresh(
    cache_key: str, max_age_seconds: int, db_path: Path | None = None
) -> str | None:
    """Return cached JSON text if present and younger than max_age_seconds."""
    entry = cache_get_entry(cache_key, db_path)
    if entry is None:
        return None
    body, fetched_at = entry
    if cache_is_fresh(fetched_at, max_age_seconds):
        return body
    return None


def cache_get_stale(cache_key: str, db_path: Path | None = None) -> str | None:
    """Return cached JSON text regardless of age (fallback when API fails)."""
    entry = cache_get_entry(cache_key, db_path)
    if entry is None:
        return None
    return entry[0]


def cache_get_json_fresh(
    cache_key: str, max_age_seconds: int, db_path: Path | None = None
) -> dict[str, Any] | list[Any] | None:
    text = cache_get_fresh(cache_key, max_age_seconds, db_path)
    if text is None:
        return None
    return json.loads(text)


def cache_set_json(
    cache_key: str, payload: dict[str, Any] | list[Any], db_path: Path | None = None
) -> None:
    cache_set(cache_key, json.dumps(payload), db_path)


_MAX_SAVED_PLAN_NAME_LEN = 120


def _normalize_plan_name(name: str | None) -> str:
    cleaned = (name or "").strip()
    if not cleaned:
        return "Weekly plan"
    if len(cleaned) > _MAX_SAVED_PLAN_NAME_LEN:
        return cleaned[:_MAX_SAVED_PLAN_NAME_LEN]
    return cleaned


def save_plan(
    constraints: dict[str, Any],
    plan: dict[str, Any],
    *,
    name: str | None = None,
    db_path: Path | None = None,
) -> int:
    """Insert a saved plan; returns new row id."""
    created_at = _utc_now_iso()
    plan_name = _normalize_plan_name(name)
    constraints_json = json.dumps(constraints)
    plan_json = json.dumps(plan)
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO saved_plans (name, constraints_json, plan_json, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (plan_name, constraints_json, plan_json, created_at),
        )
        conn.commit()
        return int(cursor.lastrowid)


def list_saved_plans(db_path: Path | None = None) -> list[dict[str, Any]]:
    """Summaries for UI list, newest first."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, name, constraints_json, plan_json, created_at
            FROM saved_plans
            ORDER BY datetime(created_at) DESC, id DESC
            """
        ).fetchall()

    summaries: list[dict[str, Any]] = []
    for row_id, name, constraints_json, plan_json, created_at in rows:
        try:
            plan = json.loads(plan_json)
        except json.JSONDecodeError:
            plan = {}
        totals = plan.get("totals") or {}
        summaries.append(
            {
                "id": int(row_id),
                "name": name or "Weekly plan",
                "created_at": created_at,
                "feasible": bool(plan.get("feasible")),
                "totals": {
                    "cost_usd": totals.get("cost_usd", 0),
                    "calories": totals.get("calories", 0),
                    "protein_g": totals.get("protein_g", 0),
                },
            }
        )
    return summaries


def get_saved_plan(plan_id: int, db_path: Path | None = None) -> dict[str, Any] | None:
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT id, name, constraints_json, plan_json, created_at
            FROM saved_plans
            WHERE id = ?
            """,
            (plan_id,),
        ).fetchone()
    if row is None:
        return None

    row_id, name, constraints_json, plan_json, created_at = row
    try:
        constraints = json.loads(constraints_json)
        plan = json.loads(plan_json)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Saved plan {plan_id} has invalid JSON.") from exc

    return {
        "id": int(row_id),
        "name": name or "Weekly plan",
        "created_at": created_at,
        "constraints": constraints,
        "plan": plan,
    }


def delete_saved_plan(plan_id: int, db_path: Path | None = None) -> bool:
    with get_connection(db_path) as conn:
        cursor = conn.execute("DELETE FROM saved_plans WHERE id = ?", (plan_id,))
        conn.commit()
        return cursor.rowcount > 0