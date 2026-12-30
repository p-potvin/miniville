"""Household Cohesion & Cross-Household Alliances (v1.13).

Pure SQLite bounded aggregation (zero in-memory graph caching):
every 7 days, identifies the strongest cross-household alliances from
`relationships` where members of two distinct households share warm bonds
(`affinity >= 35.0`), storing at most 12 alliances in `household_alliances`.
"""
from __future__ import annotations

import sqlite3
from typing import Any

from .events import NOTABLE, emit
from .timekeeper import TICKS_PER_DAY

CADENCE_DAYS = 7
MIN_BRIDGE_AFFINITY = 35.0
MAX_ALLIANCES = 12


def ensure_household_ties_schema(conn: sqlite3.Connection) -> None:
    """Create the `household_alliances` table and index if absent."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS household_alliances (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            day          INTEGER NOT NULL,
            hh_a_id      INTEGER NOT NULL REFERENCES households(id),
            hh_b_id      INTEGER NOT NULL REFERENCES households(id),
            bridge_links INTEGER NOT NULL DEFAULT 0,
            avg_affinity REAL NOT NULL DEFAULT 0.0,
            summary      TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_household_alliances_day ON household_alliances(day DESC)"
    )


def recompute_alliances(
    conn: sqlite3.Connection,
    day: int,
    seed: str = "",
    force: bool = False,
) -> dict[str, Any]:
    """Recompute cross-household alliances on a 7-day cadence."""
    ensure_household_ties_schema(conn)
    if not force:
        last = conn.execute("SELECT MAX(day) AS d FROM household_alliances").fetchone()
        if last and last["d"] is not None and (day - int(last["d"])) < CADENCE_DAYS:
            return {"updated": False, "reason": "cooldown", "alliances": 0}

    rows = conn.execute(
        """
        SELECT CASE WHEN a.household_id < b.household_id THEN a.household_id ELSE b.household_id END AS hh_a,
               CASE WHEN a.household_id < b.household_id THEN b.household_id ELSE a.household_id END AS hh_b,
               COUNT(*) AS bridge_links,
               AVG(r.affinity) AS avg_affinity
        FROM relationships r
        JOIN agents a ON a.id = r.a_id AND a.alive = 1 AND a.household_id IS NOT NULL
        JOIN agents b ON b.id = r.b_id AND b.alive = 1 AND b.household_id IS NOT NULL
        WHERE a.household_id != b.household_id
          AND r.affinity >= ?
        GROUP BY hh_a, hh_b
        ORDER BY bridge_links DESC, avg_affinity DESC
        LIMIT ?
        """,
        (MIN_BRIDGE_AFFINITY, MAX_ALLIANCES),
    ).fetchall()

    if not rows:
        return {"updated": False, "reason": "no_bridges", "alliances": 0}

    conn.execute("DELETE FROM household_alliances WHERE day = ?", (day,))
    created = 0
    for row in rows:
        hh_a, hh_b = int(row["hh_a"]), int(row["hh_b"])
        try:
            feud = conn.execute(
                """SELECT 1 FROM trust_scores t
                   JOIN agents ta ON ta.id = t.a_id AND ta.alive = 1
                   JOIN agents tb ON tb.id = t.b_id AND tb.alive = 1
                   WHERE t.grudge >= 15.0
                     AND ((ta.household_id = ? AND tb.household_id = ?)
                       OR (ta.household_id = ? AND tb.household_id = ?))
                   LIMIT 1""",
                (hh_a, hh_b, hh_b, hh_a),
            ).fetchone()
            if feud:
                continue
        except sqlite3.OperationalError:
            pass
        links = int(row["bridge_links"])
        avg_aff = round(float(row["avg_affinity"]), 1)
        names = {
            int(nr["id"]): str(nr["name"])
            for nr in conn.execute(
                "SELECT id, name FROM households WHERE id IN (?, ?)", (hh_a, hh_b)
            ).fetchall()
        }
        na = names.get(hh_a, f"Household {hh_a}")
        nb = names.get(hh_b, f"Household {hh_b}")
        summary = f"{na} & {nb} alliance ({links} warm ties, avg affinity {avg_aff})."
        conn.execute(
            """
            INSERT INTO household_alliances (day, hh_a_id, hh_b_id, bridge_links, avg_affinity, summary)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (day, hh_a, hh_b, links, avg_aff, summary),
        )
        created += 1

    emit(
        conn, day * TICKS_PER_DAY, "household_alliances_updated",
        importance=NOTABLE, alliances=created,
        summary=f"Recorded {created} cross-household alliances.",
    )
    return {"updated": True, "alliances": created}


def list_alliances(conn: sqlite3.Connection, limit: int = 12) -> list[dict[str, Any]]:
    ensure_household_ties_schema(conn)
    last = conn.execute("SELECT MAX(day) AS d FROM household_alliances").fetchone()
    if not last or last["d"] is None:
        return []
    rows = conn.execute(
        """
        SELECT ha.*,
               a.name AS hh_a_name,
               b.name AS hh_b_name
        FROM household_alliances ha
        LEFT JOIN households a ON a.id = ha.hh_a_id
        LEFT JOIN households b ON b.id = ha.hh_b_id
        WHERE ha.day = ?
        ORDER BY ha.bridge_links DESC, ha.avg_affinity DESC
        LIMIT ?
        """,
        (int(last["d"]), limit),
    ).fetchall()
    return [dict(row) for row in rows]


def household_cohesion_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    alliances = list_alliances(conn, limit=12)
    return {
        "total_alliances": len(alliances),
        "strongest_links": max((a["bridge_links"] for a in alliances), default=0),
        "alliances": alliances,
    }
