"""Per-Subject Gossip Reputation Pulse (v1.57, v4.64, v5.29).

Zero new tables, strictly bounded SQLite aggregation (`LIMIT <= 25`)
returning the most-talked-about residents in recent `gossip_items` along
with positive vs. negative sentiment counts, total reach, and a compact
`gossip_buzz_summary` distinguishing the top praised and embattled residents.
"""
from __future__ import annotations

import sqlite3
from typing import Any


def gossip_reputation_pulse(
    conn: sqlite3.Connection,
    since_day: int | None = None,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """Return up to `limit` residents ranked by recent gossip volume and reach."""
    cap = max(1, min(limit, 25))
    try:
        if since_day is None:
            latest = conn.execute("SELECT MAX(day) AS d FROM gossip_items").fetchone()
            since_day = max(0, int(latest["d"]) - 14) if latest and latest["d"] is not None else 0
        rows = conn.execute(
            """
            SELECT g.subject_id AS agent_id,
                   a.name,
                   COUNT(*) AS mentions,
                   SUM(CASE WHEN g.sentiment = 'positive' THEN 1 ELSE 0 END) AS positive_count,
                   SUM(CASE WHEN g.sentiment = 'negative' THEN 1 ELSE 0 END) AS negative_count,
                   COALESCE(SUM(g.reach_count), 0) AS total_reach
            FROM gossip_items g
            JOIN agents a ON a.id = g.subject_id
            WHERE g.day >= ?
            GROUP BY g.subject_id
            ORDER BY total_reach DESC, mentions DESC
            LIMIT ?
            """,
            (since_day, cap),
        ).fetchall()
    except sqlite3.OperationalError:
        return []

    out: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        pos = int(item.get("positive_count") or 0)
        neg = int(item.get("negative_count") or 0)
        net = pos - neg
        item["net_sentiment"] = net
        item["tone"] = "praised" if net > 0 else ("embattled" if net < 0 else "mixed")
        out.append(item)
    return out


def gossip_buzz_summary(
    conn: sqlite3.Connection,
    since_day: int | None = None,
    limit: int = 10,
) -> dict[str, Any]:
    """Return a compact summary separating top praised and embattled residents."""
    items = gossip_reputation_pulse(conn, since_day=since_day, limit=limit)
    praised = [it for it in items if it["net_sentiment"] > 0]
    embattled = [it for it in items if it["net_sentiment"] < 0]
    praised.sort(key=lambda it: (it["net_sentiment"], it["total_reach"]), reverse=True)
    embattled.sort(key=lambda it: (it["net_sentiment"], -it["total_reach"]))
    return {
        "total_subjects": len(items),
        "total_mentions": sum(int(it["mentions"]) for it in items),
        "top_praised": praised[0] if praised else None,
        "top_embattled": embattled[0] if embattled else None,
        "items": items,
    }


def gossip_buzz_headline(
    conn: sqlite3.Connection,
    since_day: int | None = None,
    limit: int = 10,
) -> str | None:
    """Return a concise observer headline highlighting the top embattled or praised resident."""
    s = gossip_buzz_summary(conn, since_day=since_day, limit=limit)
    if s["top_embattled"]:
        e = s["top_embattled"]
        return (
            f"Gossip buzz: {e['name']} is embattled "
            f"({e['mentions']} mention(s), reach {e['total_reach']})."
        )
    if s["top_praised"]:
        p = s["top_praised"]
        return (
            f"Gossip buzz: {p['name']} is praised "
            f"({p['mentions']} mention(s), reach {p['total_reach']})."
        )
    return None
