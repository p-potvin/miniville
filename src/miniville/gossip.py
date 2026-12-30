"""Bounded Clique Gossip & Reputation Ripple (v1.09).

Propagates strong positive or negative trust shifts (`favor_repaid`,
`mentorship_graduated`, `slander`) to fellow members of the speaker's
current `social_cliques` circle using strictly bounded SQLite queries:
- At most 5 seed trust updates per day
- At most 5 clique listeners per seed (<= 25 directed nudges/day)
- Zero full-graph in-memory caching (O(1) RAM footprint)
"""
from __future__ import annotations

import sqlite3
from typing import Any

from .events import MINOR, emit
from .rng import rng_for
from .timekeeper import TICKS_PER_DAY
from . import trust_ledger

MAX_SEEDS_PER_DAY = 5
MAX_LISTENERS_PER_SEED = 5
POSITIVE_RIPPLE = 1.5
NEGATIVE_RIPPLE = -2.0
NEGATIVE_GRUDGE_RIPPLE = 1.0


def ensure_gossip_schema(conn: sqlite3.Connection) -> None:
    """Create the `gossip_items` table and index if absent."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS gossip_items (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            day         INTEGER NOT NULL,
            source_id   INTEGER NOT NULL REFERENCES agents(id),
            subject_id  INTEGER NOT NULL REFERENCES agents(id),
            clique_id   INTEGER REFERENCES social_cliques(id),
            sentiment   TEXT NOT NULL,
            reach_count INTEGER NOT NULL DEFAULT 0,
            trust_delta REAL NOT NULL DEFAULT 0.0,
            summary     TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_gossip_items_day ON gossip_items(day DESC)"
    )


NEGATIVE_PREFIXES = (
    "slander",
    "favor_declined",
    "loan_default",
    "crime_victim",
    "hardship_flareup",
    "hardship_price_squeeze",
)
POSITIVE_PREFIXES = (
    "favor_repaid",
    "mentorship_graduated",
    "pantry_split",
    "pantry_praise",
)


def _classify_reason(reason: str) -> tuple[str, float, float] | None:
    if not reason:
        return None
    if any(reason.startswith(p) for p in NEGATIVE_PREFIXES):
        return ("negative", NEGATIVE_RIPPLE, NEGATIVE_GRUDGE_RIPPLE)
    if any(reason.startswith(p) for p in POSITIVE_PREFIXES):
        return ("positive", POSITIVE_RIPPLE, 0.0)
    return None


def daily_gossip_ripple(conn: sqlite3.Connection, day: int, seed: str = "") -> dict[str, Any]:
    """Spread recent trust-shifting news within active social cliques."""
    ensure_gossip_schema(conn)
    if conn.execute("SELECT id FROM gossip_items WHERE day = ? LIMIT 1", (day,)).fetchone():
        return {"held": False, "reason": "already_run", "ripples": 0}

    try:
        seeds = conn.execute(
            """
            SELECT a_id, b_id, reason
            FROM trust_scores
            WHERE last_updated_day = ? AND reason != ''
            ORDER BY ABS(trust - 50.0) DESC
            LIMIT ?
            """,
            (day, MAX_SEEDS_PER_DAY * 3),
        ).fetchall()
    except sqlite3.OperationalError:
        return {"held": False, "reason": "no_trust_table", "ripples": 0}

    if not seeds:
        return {"held": False, "reason": "no_news", "ripples": 0}

    r = rng_for(seed, f"gossip:{day}")
    items_created = 0
    total_ripples = 0

    for row in seeds:
        if items_created >= MAX_SEEDS_PER_DAY:
            break
        classified = _classify_reason(str(row["reason"]))
        if not classified:
            continue
        sentiment, t_delta, g_delta = classified
        source_id = int(row["a_id"])
        subject_id = int(row["b_id"])

        try:
            clique_row = conn.execute(
                """
                SELECT cm.clique_id, sc.name AS clique_name
                FROM clique_members cm
                JOIN social_cliques sc ON sc.id = cm.clique_id
                WHERE cm.agent_id = ?
                ORDER BY sc.day DESC, sc.size DESC
                LIMIT 1
                """,
                (source_id,),
            ).fetchone()
        except sqlite3.OperationalError:
            return {"held": False, "reason": "no_cliques_table", "ripples": 0}

        if not clique_row:
            continue
        clique_id = int(clique_row["clique_id"])
        clique_name = str(clique_row["clique_name"])

        listeners = conn.execute(
            """
            SELECT cm.agent_id
            FROM clique_members cm
            JOIN agents a ON a.id = cm.agent_id AND a.alive = 1
            WHERE cm.clique_id = ?
              AND cm.agent_id NOT IN (?, ?)
            LIMIT ?
            """,
            (clique_id, source_id, subject_id, MAX_LISTENERS_PER_SEED),
        ).fetchall()
        if not listeners:
            continue

        for ls in listeners:
            trust_ledger.adjust_trust(
                conn,
                int(ls["agent_id"]),
                subject_id,
                day,
                trust_delta=t_delta,
                grudge_delta=g_delta,
                reason=f"gossip_{sentiment}",
            )
            total_ripples += 1

        names = {
            int(nr["id"]): str(nr["name"])
            for nr in conn.execute(
                "SELECT id, name FROM agents WHERE id IN (?, ?)",
                (source_id, subject_id),
            ).fetchall()
        }
        src_name = names.get(source_id, "a neighbor")
        subj_name = names.get(subject_id, "someone")
        verb = "praised" if sentiment == "positive" else "warned against"
        summary = f"{src_name} {verb} {subj_name} in {clique_name} ({len(listeners)} heard)."

        conn.execute(
            """
            INSERT INTO gossip_items
                (day, source_id, subject_id, clique_id, sentiment, reach_count, trust_delta, summary)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (day, source_id, subject_id, clique_id, sentiment, len(listeners), t_delta, summary),
        )
        emit(
            conn, day * TICKS_PER_DAY, "clique_gossip",
            a=source_id, b=subject_id, importance=MINOR,
            sentiment=sentiment, reach_count=len(listeners), summary=summary,
        )
        items_created += 1

    return {"held": items_created > 0, "items": items_created, "ripples": total_ripples}


def list_gossip(conn: sqlite3.Connection, limit: int = 20) -> list[dict[str, Any]]:
    ensure_gossip_schema(conn)
    rows = conn.execute(
        """
        SELECT g.*,
               s.name AS source_name,
               t.name AS subject_name,
               c.name AS clique_name
        FROM gossip_items g
        LEFT JOIN agents s ON s.id = g.source_id
        LEFT JOIN agents t ON t.id = g.subject_id
        LEFT JOIN social_cliques c ON c.id = g.clique_id
        ORDER BY g.day DESC, g.id DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [dict(row) for row in rows]


def gossip_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    ensure_gossip_schema(conn)
    stats = conn.execute(
        """
        SELECT COUNT(*) AS total_items,
               COALESCE(SUM(CASE WHEN sentiment = 'positive' THEN 1 ELSE 0 END), 0) AS positive_items,
               COALESCE(SUM(CASE WHEN sentiment = 'negative' THEN 1 ELSE 0 END), 0) AS negative_items,
               COALESCE(SUM(reach_count), 0) AS total_reach
        FROM gossip_items
        """
    ).fetchone()
    return {
        "total_items": int(stats["total_items"]) if stats else 0,
        "positive_items": int(stats["positive_items"]) if stats else 0,
        "negative_items": int(stats["negative_items"]) if stats else 0,
        "total_reach": int(stats["total_reach"]) if stats else 0,
        "recent": list_gossip(conn, limit=15),
    }
