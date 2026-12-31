"""Inter-Clique Tension & Rivalry Index (v1.20, v5.41).

Pure SQLite bounded aggregation (every 7 days, <= 10 pairs, zero in-memory
graph): joins the latest `social_cliques` memberships with active `trust_scores`
grudges (`grudge >= 5.0`) to spot emergent friction between distinct village
circles.
"""
from __future__ import annotations

import sqlite3
from typing import Any

from .events import NOTABLE, emit
from .timekeeper import TICKS_PER_DAY

CADENCE_DAYS = 7
MIN_GRUDGE_FOR_RIVALRY = 5.0
MAX_RIVALRIES = 10


def ensure_clique_rivalry_schema(conn: sqlite3.Connection) -> None:
    """Create the `clique_rivalries` table and index if absent."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS clique_rivalries (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            day          INTEGER NOT NULL,
            clique_a_id  INTEGER NOT NULL REFERENCES social_cliques(id),
            clique_b_id  INTEGER NOT NULL REFERENCES social_cliques(id),
            grudge_edges INTEGER NOT NULL DEFAULT 0,
            avg_grudge   REAL NOT NULL DEFAULT 0.0,
            summary      TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_clique_rivalries_day ON clique_rivalries(day DESC)"
    )


def recompute_clique_rivalries(
    conn: sqlite3.Connection,
    day: int,
    seed: str = "",
    force: bool = False,
) -> dict[str, Any]:
    """Recompute inter-clique rivalries on a 7-day cadence."""
    ensure_clique_rivalry_schema(conn)
    if not force:
        last = conn.execute("SELECT MAX(day) AS d FROM clique_rivalries").fetchone()
        if last and last["d"] is not None and (day - int(last["d"])) < CADENCE_DAYS:
            return {"updated": False, "reason": "cooldown", "rivalries": 0}

    latest_clique_day = conn.execute("SELECT MAX(day) AS d FROM social_cliques").fetchone()
    if not latest_clique_day or latest_clique_day["d"] is None:
        return {"updated": False, "reason": "no_cliques", "rivalries": 0}
    cday = int(latest_clique_day["d"])

    rows = conn.execute(
        """
        SELECT CASE WHEN ma.clique_id < mb.clique_id THEN ma.clique_id ELSE mb.clique_id END AS ca,
               CASE WHEN ma.clique_id < mb.clique_id THEN mb.clique_id ELSE ma.clique_id END AS cb,
               COUNT(*) AS grudge_edges,
               AVG(t.grudge) AS avg_grudge
        FROM trust_scores t
        JOIN clique_members ma ON ma.agent_id = t.a_id
        JOIN social_cliques sa ON sa.id = ma.clique_id AND sa.day = ?
        JOIN clique_members mb ON mb.agent_id = t.b_id
        JOIN social_cliques sb ON sb.id = mb.clique_id AND sb.day = ?
        WHERE ma.clique_id != mb.clique_id
          AND t.grudge >= ?
        GROUP BY ca, cb
        ORDER BY grudge_edges DESC, avg_grudge DESC
        LIMIT ?
        """,
        (cday, cday, MIN_GRUDGE_FOR_RIVALRY, MAX_RIVALRIES),
    ).fetchall()

    if not rows:
        return {"updated": False, "reason": "no_rivalries", "rivalries": 0}

    conn.execute("DELETE FROM clique_rivalries WHERE day = ?", (day,))
    created = 0
    for row in rows:
        ca, cb = int(row["ca"]), int(row["cb"])
        edges = int(row["grudge_edges"])
        avg_g = round(float(row["avg_grudge"]), 1)
        names = {
            int(nr["id"]): str(nr["name"])
            for nr in conn.execute(
                "SELECT id, name FROM social_cliques WHERE id IN (?, ?)", (ca, cb)
            ).fetchall()
        }
        na = names.get(ca, f"Circle {ca}")
        nb = names.get(cb, f"Circle {cb}")
        summary = f"Tension between {na} & {nb} ({edges} grudge link(s), avg grudge {avg_g})."
        conn.execute(
            """
            INSERT INTO clique_rivalries (day, clique_a_id, clique_b_id, grudge_edges, avg_grudge, summary)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (day, ca, cb, edges, avg_g, summary),
        )
        try:
            from . import gossip
            gossip.ensure_gossip_schema(conn)
            src_row = conn.execute(
                "SELECT agent_id FROM clique_members WHERE clique_id = ? LIMIT 1", (ca,)
            ).fetchone()
            sub_row = conn.execute(
                "SELECT agent_id FROM clique_members WHERE clique_id = ? LIMIT 1", (cb,)
            ).fetchone()
            if src_row and sub_row:
                conn.execute(
                    """INSERT INTO gossip_items
                       (day, source_id, subject_id, clique_id, sentiment, reach_count, trust_delta, summary)
                       VALUES (?, ?, ?, ?, 'negative', ?, -1.5, ?)""",
                    (int(day), int(src_row["agent_id"]), int(sub_row["agent_id"]), ca, edges, summary),
                )
        except Exception:
            pass
        created += 1

    emit(
        conn, day * TICKS_PER_DAY, "clique_rivalries_updated",
        importance=NOTABLE, rivalries=created,
        summary=f"Tracked {created} inter-clique rivalry pair(s).",
    )
    return {"updated": True, "rivalries": created}


def list_clique_rivalries(conn: sqlite3.Connection, limit: int = 10) -> list[dict[str, Any]]:
    ensure_clique_rivalry_schema(conn)
    last = conn.execute("SELECT MAX(day) AS d FROM clique_rivalries").fetchone()
    if not last or last["d"] is None:
        return []
    rows = conn.execute(
        """
        SELECT cr.*,
               sa.name AS clique_a_name,
               sb.name AS clique_b_name
        FROM clique_rivalries cr
        LEFT JOIN social_cliques sa ON sa.id = cr.clique_a_id
        LEFT JOIN social_cliques sb ON sb.id = cr.clique_b_id
        WHERE cr.day = ?
        ORDER BY cr.grudge_edges DESC, cr.avg_grudge DESC
        LIMIT ?
        """,
        (int(last["d"]), limit),
    ).fetchall()
    return [dict(row) for row in rows]


def clique_rivalry_summary(conn: sqlite3.Connection, limit: int = 10) -> dict[str, Any]:
    cap = max(1, min(int(limit), 25))
    items = list_clique_rivalries(conn, limit=cap)
    peak_grudge = max((r["avg_grudge"] for r in items), default=0.0)
    flareups_7d = 0
    try:
        latest = conn.execute("SELECT MAX(day) AS d FROM hardship_events").fetchone()
        if latest and latest["d"] is not None:
            cutoff = int(latest["d"]) - 7
            frow = conn.execute(
                "SELECT COUNT(*) AS n FROM hardship_events "
                "WHERE kind = 'feud_flareup' AND day > ?",
                (cutoff,),
            ).fetchone()
            if frow:
                flareups_7d = int(frow["n"] or 0)
    except sqlite3.OperationalError:
        pass
    return {
        "total_rivalries": len(items),
        "peak_grudge": peak_grudge,
        "hardship_flareups_7d": flareups_7d,
        "escalated": bool(peak_grudge >= 15.0 or flareups_7d > 0),
        "rivalries": items,
    }


def rivalry_headline(conn: sqlite3.Connection, limit: int = 10) -> str | None:
    """Return a concise observer headline for the sharpest inter-clique rivalry."""
    s = clique_rivalry_summary(conn, limit=limit)
    if s["total_rivalries"] == 0:
        return None
    top = s["rivalries"][0]
    tag = "escalated" if s["escalated"] else "simmering"
    return (
        f"Circle rivalry ({tag}): {top['clique_a_name']} vs {top['clique_b_name']} "
        f"({top['grudge_edges']} grudge link(s), avg {top['avg_grudge']})."
    )
