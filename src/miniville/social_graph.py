"""Bounded Triadic Closure & Mutual-Friend Introductions (v1.03).

Uses indexed SQLite queries with strict per-day caps (no full in-memory
adjacency graph) so memory usage stays O(1) even on large villages:
if resident B is close to both A and C (affinity >= 45), B may introduce
them, warming their `relationships` row and logging the introduction.
"""
from __future__ import annotations

import sqlite3
from typing import Any

from .events import NOTABLE, emit
from .rng import rng_for
from .timekeeper import TICKS_PER_DAY

MIN_SHARED_AFFINITY = 45.0
MAX_INTROS_PER_DAY = 8
INTRO_FAMILIARITY_BUMP = 12.0
INTRO_AFFINITY_BUMP = 6.0


def ensure_social_graph_schema(conn: sqlite3.Connection) -> None:
    """Create the `social_introductions` table and supporting indexes."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS social_introductions (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            day             INTEGER NOT NULL,
            introducer_id   INTEGER NOT NULL REFERENCES agents(id),
            a_id            INTEGER NOT NULL REFERENCES agents(id),
            b_id            INTEGER NOT NULL REFERENCES agents(id),
            affinity_delta  REAL NOT NULL DEFAULT 0,
            summary         TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_social_intros_day ON social_introductions(day DESC)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_relationships_affinity ON relationships(a_id, affinity DESC)"
    )


def _norm_pair(x: int, y: int) -> tuple[int, int]:
    return (x, y) if x < y else (y, x)


def _find_candidates(conn: sqlite3.Connection, introducer_id: int) -> list[tuple[int, int]]:
    """Fetch top-affinity neighbors of `introducer_id` using a bounded query."""
    rows = conn.execute(
        """
        SELECT CASE WHEN r.a_id = ? THEN r.b_id ELSE r.a_id END AS friend_id,
               r.affinity
        FROM relationships r
        JOIN agents a ON a.id = CASE WHEN r.a_id = ? THEN r.b_id ELSE r.a_id END
        WHERE (r.a_id = ? OR r.b_id = ?)
          AND r.affinity >= ?
          AND a.alive = 1
        ORDER BY r.affinity DESC
        LIMIT 12
        """,
        (introducer_id, introducer_id, introducer_id, introducer_id, MIN_SHARED_AFFINITY),
    ).fetchall()
    friends = [int(row["friend_id"]) for row in rows]
    pairs: list[tuple[int, int]] = []
    for i in range(len(friends)):
        for j in range(i + 1, len(friends)):
            pairs.append(_norm_pair(friends[i], friends[j]))
    return pairs


def daily_introductions(
    conn: sqlite3.Connection,
    day: int,
    seed: str,
    max_intros: int = MAX_INTROS_PER_DAY,
) -> dict[str, Any]:
    """Run up to `max_intros` mutual-friend introductions for `day`."""
    ensure_social_graph_schema(conn)
    if conn.execute("SELECT id FROM social_introductions WHERE day = ? LIMIT 1", (day,)).fetchone():
        return {"held": False, "reason": "already_run", "count": 0}

    r = rng_for(seed, f"social_graph:{day}")
    introducers = conn.execute(
        """
        SELECT id, name FROM agents
        WHERE alive = 1 AND is_child = 0
        ORDER BY id ASC
        LIMIT 60
        """
    ).fetchall()
    if len(introducers) < 3:
        return {"held": False, "reason": "not_enough_people", "count": 0}

    pool = list(introducers)
    r.shuffle(pool)
    created = 0

    for bridge in pool:
        if created >= max_intros:
            break
        bridge_id = int(bridge["id"])
        candidates = _find_candidates(conn, bridge_id)
        if not candidates:
            continue
        r.shuffle(candidates)
        for a_id, b_id in candidates:
            existing = conn.execute(
                "SELECT familiarity, affinity FROM relationships WHERE a_id = ? AND b_id = ?",
                (a_id, b_id),
            ).fetchone()
            # Prefer strangers or low-familiarity pairs to grow the graph organically.
            if existing and float(existing["familiarity"]) >= 35.0:
                continue

            names = {
                int(row["id"]): str(row["name"])
                for row in conn.execute(
                    "SELECT id, name FROM agents WHERE id IN (?, ?)",
                    (a_id, b_id),
                ).fetchall()
            }
            if len(names) < 2:
                continue

            tick = day * TICKS_PER_DAY
            if existing:
                conn.execute(
                    """
                    UPDATE relationships
                    SET familiarity = MIN(100, familiarity + ?),
                        affinity = MIN(100, affinity + ?),
                        interactions = interactions + 1,
                        last_met_tick = ?,
                        label = CASE WHEN label = 'stranger' THEN 'acquaintance' ELSE label END
                    WHERE a_id = ? AND b_id = ?
                    """,
                    (INTRO_FAMILIARITY_BUMP, INTRO_AFFINITY_BUMP, tick, a_id, b_id),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO relationships
                        (a_id, b_id, familiarity, affinity, romance, label, interactions, last_met_tick)
                    VALUES (?, ?, ?, ?, 0, 'acquaintance', 1, ?)
                    """,
                    (a_id, b_id, INTRO_FAMILIARITY_BUMP, INTRO_AFFINITY_BUMP, tick),
                )

            summary = f"{bridge['name']} introduced {names[a_id]} to {names[b_id]}."
            conn.execute(
                """
                INSERT INTO social_introductions
                    (day, introducer_id, a_id, b_id, affinity_delta, summary)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (day, bridge_id, a_id, b_id, INTRO_AFFINITY_BUMP, summary),
            )
            emit(
                conn, tick, "social_introduction",
                a=a_id, b=b_id, importance=NOTABLE,
                introducer_id=bridge_id, summary=summary,
            )
            created += 1
            break

    return {"held": created > 0, "count": created}


def list_introductions(conn: sqlite3.Connection, limit: int = 20) -> list[dict[str, Any]]:
    ensure_social_graph_schema(conn)
    rows = conn.execute(
        """
        SELECT s.*,
               i.name AS introducer_name,
               a.name AS a_name,
               b.name AS b_name
        FROM social_introductions s
        LEFT JOIN agents i ON i.id = s.introducer_id
        LEFT JOIN agents a ON a.id = s.a_id
        LEFT JOIN agents b ON b.id = s.b_id
        ORDER BY s.day DESC, s.id DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [dict(row) for row in rows]


def social_graph_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    ensure_social_graph_schema(conn)
    stats = conn.execute(
        """
        SELECT COUNT(*) AS total_introductions,
               COALESCE(AVG(affinity_delta), 0) AS avg_affinity_delta
        FROM social_introductions
        """
    ).fetchone()
    edge_count = conn.execute("SELECT COUNT(*) AS n FROM relationships").fetchone()["n"]
    return {
        "total_edges": int(edge_count),
        "total_introductions": int(stats["total_introductions"]) if stats else 0,
        "avg_affinity_delta": round(float(stats["avg_affinity_delta"]), 2) if stats else 0.0,
        "recent": list_introductions(conn, limit=15),
    }
