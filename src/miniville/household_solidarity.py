"""Internal Household Solidarity Index (v1.40, v5.24).

Zero new tables, strictly bounded SQLite read-only aggregation computing
internal cohesion (average intra-household affinity and trust) across
multi-member living households (`LIMIT <= 25`).
"""
from __future__ import annotations

import sqlite3
from typing import Any


def household_solidarity_ranking(conn: sqlite3.Connection, limit: int = 15) -> list[dict[str, Any]]:
    """Return multi-member households ranked by internal solidarity score."""
    cap = max(1, min(limit, 50))
    try:
        rows = conn.execute(
            """
            SELECT h.id AS household_id,
                   h.name AS household_name,
                   COUNT(DISTINCT a.id) AS members,
                   COALESCE(AVG(r.affinity), 0.0) AS avg_affinity
            FROM households h
            JOIN agents a ON a.household_id = h.id AND a.alive = 1
            LEFT JOIN agents b ON b.household_id = h.id AND b.alive = 1 AND b.id > a.id
            LEFT JOIN relationships r
              ON r.a_id = a.id AND r.b_id = b.id
            GROUP BY h.id
            HAVING members >= 2
            ORDER BY avg_affinity DESC, h.id ASC
            LIMIT ?
            """,
            (cap,),
        ).fetchall()
    except sqlite3.OperationalError:
        return []

    results: list[dict[str, Any]] = []
    for row in rows:
        hid = int(row["household_id"])
        trust_row = None
        try:
            trust_row = conn.execute(
                """
                SELECT AVG(t.trust) AS avg_trust, AVG(t.grudge) AS avg_grudge
                FROM trust_scores t
                JOIN agents a ON a.id = t.a_id AND a.household_id = ? AND a.alive = 1
                JOIN agents b ON b.id = t.b_id AND b.household_id = ? AND b.alive = 1
                WHERE t.a_id != t.b_id
                """,
                (hid, hid),
            ).fetchone()
        except sqlite3.OperationalError:
            pass

        avg_aff = round(float(row["avg_affinity"] or 0.0), 1)
        avg_trust = round(float(trust_row["avg_trust"]) if trust_row and trust_row["avg_trust"] is not None else 50.0, 1)
        avg_grudge = round(float(trust_row["avg_grudge"]) if trust_row and trust_row["avg_grudge"] is not None else 0.0, 1)
        solidarity = round(max(0.0, min(100.0, (avg_aff * 0.45) + (avg_trust * 0.55) - (avg_grudge * 0.8))), 1)
        results.append({
            "household_id": hid,
            "household_name": str(row["household_name"]),
            "members": int(row["members"]),
            "avg_affinity": avg_aff,
            "avg_trust": avg_trust,
            "avg_grudge": avg_grudge,
            "solidarity_score": solidarity,
        })

    results.sort(key=lambda x: (-x["solidarity_score"], x["household_id"]))
    return results


def solidarity_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    items = household_solidarity_ranking(conn, limit=15)
    return {
        "count": len(items),
        "strongest": items[0] if items else None,
        "most_strained": items[-1] if len(items) >= 2 else None,
        "households": items,
    }


def solidarity_headline(conn: sqlite3.Connection) -> str | None:
    """Return a concise observer headline summarizing household solidarity."""
    s = solidarity_summary(conn)
    if not s["strongest"]:
        return None
    top = s["strongest"]
    if s["most_strained"]:
        low = s["most_strained"]
        return (
            f"Households: {top['household_name']} warmest ({top['solidarity_score']}), "
            f"{low['household_name']} most strained ({low['solidarity_score']})."
        )
    return f"Households: {top['household_name']} leads solidarity ({top['solidarity_score']})."


def household_wellbeing_snapshot(conn: sqlite3.Connection, limit: int = 5) -> dict[str, Any]:
    """Combine top cohesive households with latest regional price & grid context."""
    from . import outside_world
    ranking = household_solidarity_ranking(conn, limit=max(1, min(int(limit), 20)))
    ow = outside_world.latest_status(conn)
    grid_status = None
    try:
        row = conn.execute(
            "SELECT grid_status FROM utility_days ORDER BY day DESC LIMIT 1"
        ).fetchone()
        if row:
            grid_status = str(row["grid_status"])
    except sqlite3.OperationalError:
        pass
    hardship_resilience = {
        "price_squeezes": 0,
        "feud_flareups": 0,
        "pantry_splits": 0,
        "total_shared_cents": 0,
    }
    try:
        from . import hardship_events
        hs = hardship_events.hardship_status(conn, limit=1)
        hardship_resilience = {
            "price_squeezes": hs["price_squeezes"],
            "feud_flareups": hs["feud_flareups"],
            "pantry_splits": hs["pantry_splits"],
            "total_shared_cents": hs["total_shared_cents"],
        }
    except Exception:
        pass
    weather_severity = 0
    try:
        wrow = conn.execute(
            "SELECT severity FROM weather_days ORDER BY day DESC LIMIT 1"
        ).fetchone()
        if wrow and wrow["severity"] is not None:
            weather_severity = int(wrow["severity"])
    except sqlite3.OperationalError:
        pass
    crisis_alert = (weather_severity >= 2) or (grid_status == "brownout")
    exposed_households = len(ranking) if crisis_alert else 0

    return {
        "households": ranking,
        "count": len(ranking),
        "price_multiplier": float(ow["price_multiplier"]) if ow else 1.0,
        "freight_status": str(ow["freight_status"]) if ow else None,
        "grid_status": grid_status,
        "weather_severity": weather_severity,
        "crisis_alert": crisis_alert,
        "exposed_households": exposed_households,
        "hardship_resilience": hardship_resilience,
    }
