"""Directed Trust, Reliability & Grudge Decay Ledger (v1.04).

Tracks asymmetric pairwise trust (`a_id` toward `b_id`) in a compact indexed
SQLite table with zero in-memory graph caching:
- `trust` (0..100): interpersonal confidence
- `reliability` (0..100): track record of keeping commitments / favors
- `grudge` (0..100): lingering friction that decays gradually with time

Daily maintenance touches strictly bounded batches so RAM stays O(1).
"""
from __future__ import annotations

import sqlite3
from typing import Any

MAX_DECAY_ROWS_PER_DAY = 120
GRUDGE_DECAY_PER_STEP = 1.5
INTRO_TRUST_BUMP = 4.0
DEFAULT_TRUST = 50.0
DEFAULT_RELIABILITY = 50.0


def ensure_trust_schema(conn: sqlite3.Connection) -> None:
    """Create the `trust_scores` table and supporting indexes."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS trust_scores (
            a_id             INTEGER NOT NULL REFERENCES agents(id),
            b_id             INTEGER NOT NULL REFERENCES agents(id),
            trust            REAL NOT NULL DEFAULT 50.0,
            reliability      REAL NOT NULL DEFAULT 50.0,
            grudge           REAL NOT NULL DEFAULT 0.0,
            last_updated_day INTEGER NOT NULL DEFAULT 0,
            reason           TEXT NOT NULL DEFAULT '',
            PRIMARY KEY (a_id, b_id)
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_trust_scores_grudge ON trust_scores(grudge DESC)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_trust_scores_trust ON trust_scores(trust DESC)"
    )


def _clamp(val: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, val))


def adjust_trust(
    conn: sqlite3.Connection,
    a_id: int,
    b_id: int,
    day: int,
    trust_delta: float = 0.0,
    reliability_delta: float = 0.0,
    grudge_delta: float = 0.0,
    reason: str = "",
) -> dict[str, Any]:
    """Apply a bounded delta to directed trust `(a_id -> b_id)`."""
    ensure_trust_schema(conn)
    if a_id == b_id:
        return {"updated": False}
    row = conn.execute(
        "SELECT trust, reliability, grudge FROM trust_scores WHERE a_id = ? AND b_id = ?",
        (a_id, b_id),
    ).fetchone()
    if row:
        trust = _clamp(float(row["trust"]) + trust_delta)
        rel = _clamp(float(row["reliability"]) + reliability_delta)
        grudge = _clamp(float(row["grudge"]) + grudge_delta)
        conn.execute(
            """
            UPDATE trust_scores
            SET trust = ?, reliability = ?, grudge = ?, last_updated_day = ?, reason = ?
            WHERE a_id = ? AND b_id = ?
            """,
            (trust, rel, grudge, day, reason[:120], a_id, b_id),
        )
    else:
        trust = _clamp(DEFAULT_TRUST + trust_delta)
        rel = _clamp(DEFAULT_RELIABILITY + reliability_delta)
        grudge = _clamp(grudge_delta)
        conn.execute(
            """
            INSERT INTO trust_scores
                (a_id, b_id, trust, reliability, grudge, last_updated_day, reason)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (a_id, b_id, trust, rel, grudge, day, reason[:120]),
        )
    return {"updated": True, "trust": trust, "reliability": rel, "grudge": grudge}


def daily_trust_sync(conn: sqlite3.Connection, day: int, seed: str = "") -> dict[str, Any]:
    """Decay stale grudges and seed trust from same-day introductions."""
    ensure_trust_schema(conn)
    # 1. Bounded grudge decay on stale rows
    stale = conn.execute(
        """
        SELECT a_id, b_id, grudge
        FROM trust_scores
        WHERE grudge > 0 AND last_updated_day < ?
        ORDER BY grudge DESC
        LIMIT ?
        """,
        (day, MAX_DECAY_ROWS_PER_DAY),
    ).fetchall()
    decayed = 0
    for row in stale:
        new_grudge = max(0.0, float(row["grudge"]) - GRUDGE_DECAY_PER_STEP)
        conn.execute(
            "UPDATE trust_scores SET grudge = ?, last_updated_day = ? WHERE a_id = ? AND b_id = ?",
            (new_grudge, day, int(row["a_id"]), int(row["b_id"])),
        )
        decayed += 1

    # 2. Warm directed trust from today's mutual-friend introductions (if table exists)
    intro_updates = 0
    try:
        intros = conn.execute(
            "SELECT a_id, b_id FROM social_introductions WHERE day = ? LIMIT 30",
            (day,),
        ).fetchall()
        for row in intros:
            a_id, b_id = int(row["a_id"]), int(row["b_id"])
            adjust_trust(conn, a_id, b_id, day, trust_delta=INTRO_TRUST_BUMP, reason="mutual_intro")
            adjust_trust(conn, b_id, a_id, day, trust_delta=INTRO_TRUST_BUMP, reason="mutual_intro")
            intro_updates += 2
    except sqlite3.OperationalError:
        pass

    return {"decayed": decayed, "intro_updates": intro_updates}


def list_top_bonds(conn: sqlite3.Connection, limit: int = 20) -> list[dict[str, Any]]:
    ensure_trust_schema(conn)
    rows = conn.execute(
        """
        SELECT t.*, a.name AS a_name, b.name AS b_name
        FROM trust_scores t
        LEFT JOIN agents a ON a.id = t.a_id
        LEFT JOIN agents b ON b.id = t.b_id
        ORDER BY t.trust DESC, t.reliability DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [dict(r) for r in rows]


def list_active_grudges(conn: sqlite3.Connection, limit: int = 20) -> list[dict[str, Any]]:
    ensure_trust_schema(conn)
    rows = conn.execute(
        """
        SELECT t.*, a.name AS a_name, b.name AS b_name
        FROM trust_scores t
        LEFT JOIN agents a ON a.id = t.a_id
        LEFT JOIN agents b ON b.id = t.b_id
        WHERE t.grudge > 0
        ORDER BY t.grudge DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [dict(r) for r in rows]


def trust_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    ensure_trust_schema(conn)
    stats = conn.execute(
        """
        SELECT COUNT(*) AS total_pairs,
               COALESCE(AVG(trust), 50.0) AS avg_trust,
               COALESCE(AVG(reliability), 50.0) AS avg_reliability,
               COALESCE(SUM(CASE WHEN grudge > 0 THEN 1 ELSE 0 END), 0) AS active_grudges
        FROM trust_scores
        """
    ).fetchone()
    return {
        "total_pairs": int(stats["total_pairs"]) if stats else 0,
        "avg_trust": round(float(stats["avg_trust"]), 2) if stats else 50.0,
        "avg_reliability": round(float(stats["avg_reliability"]), 2) if stats else 50.0,
        "active_grudges": int(stats["active_grudges"]) if stats else 0,
        "top_bonds": list_top_bonds(conn, limit=10),
        "active_grudge_list": list_active_grudges(conn, limit=10),
    }
