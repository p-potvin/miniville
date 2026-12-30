"""Active Cross-Household Alliance Summary (v1.65).

Zero new tables, bounded SQLite read-only query (`LIMIT <= 15`) listing
the strongest active cross-household alliances joined with household names
and cumulative gift exchanges between their members.
"""
from __future__ import annotations

import sqlite3
from typing import Any


def list_active_alliances(conn: sqlite3.Connection, limit: int = 10) -> list[dict[str, Any]]:
    """Return strongest active household alliances with gift exchange counts."""
    cap = max(1, min(limit, 25))
    try:
        latest = conn.execute("SELECT MAX(day) AS d FROM household_alliances").fetchone()
        if not latest or latest["d"] is None:
            return []
        day = int(latest["d"])
        rows = conn.execute(
            """
            SELECT ha.hh_a_id,
                   ha.hh_b_id,
                   a.name AS hh_a_name,
                   b.name AS hh_b_name,
                   ha.bridge_links,
                   ROUND(ha.avg_affinity, 1) AS avg_affinity
            FROM household_alliances ha
            LEFT JOIN households a ON a.id = ha.hh_a_id
            LEFT JOIN households b ON b.id = ha.hh_b_id
            WHERE ha.day = ?
            ORDER BY ha.bridge_links DESC, ha.avg_affinity DESC
            LIMIT ?
            """,
            (day, cap),
        ).fetchall()
    except sqlite3.OperationalError:
        return []

    out: list[dict[str, Any]] = []
    for row in rows:
        hh_a, hh_b = int(row["hh_a_id"]), int(row["hh_b_id"])
        gift_count = 0
        gift_cents = 0
        try:
            g = conn.execute(
                """
                SELECT COUNT(*) AS n, COALESCE(SUM(hg.amount_cents), 0) AS total_cents
                FROM household_gifts hg
                JOIN agents ga ON ga.id = hg.giver_id
                JOIN agents ra ON ra.id = hg.receiver_id
                WHERE (ga.household_id = ? AND ra.household_id = ?)
                   OR (ga.household_id = ? AND ra.household_id = ?)
                """,
                (hh_a, hh_b, hh_b, hh_a),
            ).fetchone()
            if g:
                gift_count = int(g["n"] or 0)
                gift_cents = int(g["total_cents"] or 0)
        except sqlite3.OperationalError:
            pass
        item = dict(row)
        item["gifts_exchanged"] = gift_count
        item["gift_cents_exchanged"] = gift_cents
        out.append(item)
    return out


def alliances_summary(conn: sqlite3.Connection, limit: int = 10) -> dict[str, Any]:
    """Return aggregate summary of active cross-household alliances and gifts."""
    items = list_active_alliances(conn, limit=limit)
    return {
        "count": len(items),
        "total_gifts_exchanged": sum(int(it.get("gifts_exchanged") or 0) for it in items),
        "total_gift_cents": sum(int(it.get("gift_cents_exchanged") or 0) for it in items),
        "top_alliance": items[0] if items else None,
        "alliances": items,
    }
