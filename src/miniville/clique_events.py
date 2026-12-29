"""Emergent Clique Gatherings (v1.32).

At most once per day, one active `social_cliques` circle gathers at a local
venue (public place / cafe / park). Up to 6 attendees receive a mild social
and fun boost and warm intra-clique `trust_scores` slightly, recorded in
`clique_gatherings`. Strictly bounded SQLite queries (O(1) RAM).
"""
from __future__ import annotations

import sqlite3
from typing import Any

from .events import MINOR, emit
from .rng import rng_for
from .timekeeper import TICKS_PER_DAY
from . import trust_ledger

MAX_ATTENDEES = 6
TRUST_WARMTH = 1.0


def ensure_clique_events_schema(conn: sqlite3.Connection) -> None:
    """Create the `clique_gatherings` table and index if absent."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS clique_gatherings (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            day        INTEGER NOT NULL,
            clique_id  INTEGER NOT NULL REFERENCES social_cliques(id),
            place_id   INTEGER REFERENCES places(id),
            attendees  INTEGER NOT NULL DEFAULT 0,
            summary    TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_clique_gatherings_day ON clique_gatherings(day DESC)"
    )


def daily_clique_gathering(conn: sqlite3.Connection, day: int, seed: str = "") -> dict[str, Any]:
    """Host at most one bounded clique gathering for `day`."""
    ensure_clique_events_schema(conn)
    if conn.execute("SELECT id FROM clique_gatherings WHERE day = ? LIMIT 1", (day,)).fetchone():
        return {"held": False, "reason": "already_run", "attendees": 0}

    try:
        urow = conn.execute(
            "SELECT grid_status FROM utility_days ORDER BY day DESC LIMIT 1"
        ).fetchone()
        if urow and urow["grid_status"] == "brownout":
            return {"held": False, "reason": "brownout_deferred", "attendees": 0}
    except sqlite3.OperationalError:
        pass
    try:
        wrow = conn.execute(
            "SELECT severity FROM weather_days ORDER BY day DESC LIMIT 1"
        ).fetchone()
        if wrow and wrow["severity"] is not None and int(wrow["severity"]) >= 3:
            return {"held": False, "reason": "storm_deferred", "attendees": 0}
    except sqlite3.OperationalError:
        pass

    try:
        cliques = conn.execute(
            """
            SELECT id, name, size
            FROM social_cliques
            WHERE day = (SELECT MAX(day) FROM social_cliques)
            ORDER BY size DESC, id ASC
            LIMIT 6
            """
        ).fetchall()
    except sqlite3.OperationalError:
        return {"held": False, "reason": "no_cliques_table", "attendees": 0}

    if not cliques:
        return {"held": False, "reason": "no_cliques", "attendees": 0}

    r = rng_for(seed, f"clique_gather:{day}")
    chosen = r.choice(cliques)
    cid = int(chosen["id"])
    cname = str(chosen["name"])

    members = conn.execute(
        """
        SELECT cm.agent_id
        FROM clique_members cm
        JOIN agents a ON a.id = cm.agent_id AND a.alive = 1
        WHERE cm.clique_id = ?
        LIMIT ?
        """,
        (cid, MAX_ATTENDEES),
    ).fetchall()
    m_ids = [int(m["agent_id"]) for m in members]
    if len(m_ids) < 2:
        return {"held": False, "reason": "too_few_members", "attendees": 0}

    try:
        place = conn.execute(
            """SELECT p.id, p.name FROM places p
               WHERE p.kind IN ('public', 'civic', 'food', 'park')
                 AND NOT EXISTS (
                     SELECT 1 FROM boycotts b
                     WHERE b.place_id = p.id AND b.until_day >= ?
                 )
               ORDER BY p.id ASC LIMIT 6""",
            (int(day),),
        ).fetchall()
    except sqlite3.OperationalError:
        place = conn.execute(
            "SELECT id, name FROM places WHERE kind IN ('public', 'civic', 'food', 'park') ORDER BY id ASC LIMIT 6"
        ).fetchall()
    place_row = r.choice(place) if place else None
    place_id = int(place_row["id"]) if place_row else None
    place_name = str(place_row["name"]) if place_row else "town square"

    for aid in m_ids:
        conn.execute(
            "UPDATE agent_state SET social = MIN(100, social + 3), fun = MIN(100, fun + 3) WHERE agent_id = ?",
            (aid,),
        )

    # Ring-neighbor trust bump keeps SQL writes O(N) instead of O(N^2)
    for i, a_id in enumerate(m_ids):
        b_id = m_ids[(i + 1) % len(m_ids)]
        if a_id != b_id:
            trust_ledger.adjust_trust(
                conn, a_id, b_id, day,
                trust_delta=TRUST_WARMTH, grudge_delta=-0.5, reason="clique_gathering",
            )

    summary = f"{cname} met up at {place_name} ({len(m_ids)} attended)."
    conn.execute(
        """
        INSERT INTO clique_gatherings (day, clique_id, place_id, attendees, summary)
        VALUES (?, ?, ?, ?, ?)
        """,
        (day, cid, place_id, len(m_ids), summary),
    )
    try:
        from . import gossip
        gossip.ensure_gossip_schema(conn)
        conn.execute(
            """INSERT INTO gossip_items
               (day, source_id, subject_id, clique_id, sentiment, reach_count, trust_delta, summary)
               VALUES (?, ?, ?, ?, 'positive', ?, 1.0, ?)""",
            (int(day), m_ids[0], m_ids[1], cid, len(m_ids), summary),
        )
    except Exception:
        pass
    emit(
        conn, day * TICKS_PER_DAY, "clique_gathering",
        place_id=place_id, importance=MINOR,
        clique_id=cid, attendees=len(m_ids), summary=summary,
    )
    return {"held": True, "clique_id": cid, "attendees": len(m_ids), "summary": summary}


def list_clique_gatherings(conn: sqlite3.Connection, limit: int = 15) -> list[dict[str, Any]]:
    ensure_clique_events_schema(conn)
    rows = conn.execute(
        """
        SELECT g.*, sc.name AS clique_name, p.name AS place_name
        FROM clique_gatherings g
        LEFT JOIN social_cliques sc ON sc.id = g.clique_id
        LEFT JOIN places p ON p.id = g.place_id
        ORDER BY g.day DESC, g.id DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [dict(row) for row in rows]


def clique_gatherings_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    ensure_clique_events_schema(conn)
    stats = conn.execute(
        "SELECT COUNT(*) AS total, COALESCE(SUM(attendees), 0) AS total_attendees FROM clique_gatherings"
    ).fetchone()
    return {
        "total_gatherings": int(stats["total"]) if stats else 0,
        "total_attendees": int(stats["total_attendees"]) if stats else 0,
        "recent": list_clique_gatherings(conn, limit=10),
    }
