"""Bounded SQLite detector for dormant/fading trust ties (v2.63, v5.19)."""
from __future__ import annotations

import sqlite3
from typing import Any


def dormant_ties(
    conn: sqlite3.Connection,
    *,
    current_day: int | None = None,
    min_age_days: int = 14,
    limit: int = 15,
) -> list[dict[str, Any]]:
    """Return bounded list of living trust edges untouched for >= min_age_days."""
    lim = max(1, min(int(limit), 100))
    age_floor = max(1, int(min_age_days))
    if current_day is None:
        row = conn.execute("SELECT MAX(last_updated_day) AS max_day FROM trust_scores").fetchone()
        ref_day = int(row["max_day"] or 0) if row else 0
    else:
        ref_day = int(current_day)
    cutoff = ref_day - age_floor
    rows = conn.execute(
        """SELECT
               a.id AS a_id,
               a.name AS a_name,
               b.id AS b_id,
               b.name AS b_name,
               ROUND(t.trust, 2) AS trust,
               ROUND(t.grudge, 2) AS grudge,
               t.last_updated_day AS last_updated_day,
               (? - t.last_updated_day) AS days_idle,
               COALESCE(t.reason, 'unspecified') AS reason
           FROM trust_scores t
           JOIN agents a ON a.id = t.a_id
           JOIN agents b ON b.id = t.b_id
           WHERE a.alive = 1 AND b.alive = 1
             AND t.last_updated_day <= ?
           ORDER BY days_idle DESC, t.trust DESC, a.id ASC
           LIMIT ?""",
        (ref_day, cutoff, lim),
    ).fetchall()
    return [
        {
            "a_id": int(r["a_id"]),
            "a_name": str(r["a_name"]),
            "b_id": int(r["b_id"]),
            "b_name": str(r["b_name"]),
            "trust": float(r["trust"]),
            "grudge": float(r["grudge"]),
            "last_updated_day": int(r["last_updated_day"]),
            "days_idle": int(r["days_idle"]),
            "reason": str(r["reason"]),
        }
        for r in rows
    ]


def dormant_summary(
    conn: sqlite3.Connection,
    *,
    current_day: int | None = None,
    min_age_days: int = 14,
    limit: int = 15,
) -> dict[str, Any]:
    """Summarize dormant trust ties and count those still carrying a grudge."""
    items = dormant_ties(conn, current_day=current_day, min_age_days=min_age_days, limit=limit)
    with_grudge = sum(1 for it in items if float(it.get("grudge") or 0.0) >= 1.0)
    return {
        "total": len(items),
        "with_grudge_count": with_grudge,
        "oldest_tie": items[0] if items else None,
        "ties": items,
    }


def dormant_headline(
    conn: sqlite3.Connection,
    *,
    current_day: int | None = None,
    min_age_days: int = 14,
    limit: int = 15,
) -> str | None:
    """Return a concise observer headline for the oldest dormant tie."""
    summary = dormant_summary(
        conn, current_day=current_day, min_age_days=min_age_days, limit=limit
    )
    oldest = summary.get("oldest_tie")
    if not oldest:
        return None
    grudge_note = (
        f", {summary['with_grudge_count']} carrying grudges"
        if int(summary.get("with_grudge_count") or 0) > 0
        else ""
    )
    return (
        f"Oldest dormant tie: {oldest['a_name']} -> {oldest['b_name']} "
        f"({oldest['days_idle']}d idle; {summary['total']} total{grudge_note})."
    )
