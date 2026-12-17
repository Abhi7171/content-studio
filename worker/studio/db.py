"""Thin database layer over the queue functions in the migration."""
from __future__ import annotations

import json
import os
from contextlib import contextmanager
from typing import Any, Iterator

import psycopg
from psycopg.rows import dict_row


def connect(dsn: str | None = None) -> psycopg.Connection:
    return psycopg.connect(dsn or os.environ["DATABASE_URL"], row_factory=dict_row, autocommit=True)


@contextmanager
def tx(conn: psycopg.Connection) -> Iterator[psycopg.Connection]:
    with conn.transaction():
        yield conn


def claim(conn: psycopg.Connection, worker: str, kinds: list[str]) -> dict[str, Any] | None:
    row = conn.execute("select * from claim_job(%s, %s::job_kind[])", (worker, kinds)).fetchone()
    return row if row and row.get("id") else None


def complete(conn: psycopg.Connection, job_id: int, result: dict[str, Any] | None = None) -> None:
    conn.execute("select complete_job(%s, %s::jsonb)", (job_id, json.dumps(result or {})))


def fail(conn: psycopg.Connection, job_id: int, error: str) -> str:
    return conn.execute("select fail_job(%s, %s) as s", (job_id, error[:4000])).fetchone()["s"]


def enqueue(conn: psycopg.Connection, owner: str, video_id: str | None, kind: str,
            payload: dict[str, Any] | None = None) -> int:
    return conn.execute(
        "insert into jobs(owner, video_id, kind, payload) values (%s,%s,%s,%s::jsonb) returning id",
        (owner, video_id, kind, json.dumps(payload or {}))).fetchone()["id"]


def budget_left_inr(conn: psycopg.Connection, owner: str) -> float:
    return float(conn.execute("select budget_left_inr(%s) as b", (owner,)).fetchone()["b"])


def log_cost(conn: psycopg.Connection, owner: str, job_id: int | None, provider: str, model: str | None,
             usd: float, input_tokens: int = 0, output_tokens: int = 0, units: float = 0) -> None:
    conn.execute(
        "insert into cost_events(owner, job_id, provider, model, input_tokens, output_tokens, units, usd)"
        " values (%s,%s,%s,%s,%s,%s,%s,%s)",
        (owner, job_id, provider, model, input_tokens, output_tokens, units, usd))


def video(conn: psycopg.Connection, video_id: str) -> dict[str, Any]:
    return conn.execute(
        "select v.*, c.brand, c.platform, c.made_for_kids, c.external_id as channel_external_id, c.slug as channel_slug"
        " from videos v join channels c on c.id = v.channel_id where v.id = %s", (video_id,)).fetchone()


def set_status(conn: psycopg.Connection, video_id: str, status: str) -> None:
    conn.execute("update videos set status = %s where id = %s", (status, video_id))


def has_approval(conn: psycopg.Connection, video_id: str, version: int) -> bool:
    return bool(conn.execute("select has_approval(%s, %s) as ok", (video_id, version)).fetchone()["ok"])
