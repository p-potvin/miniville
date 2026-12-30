"""Bounded SQLite breakdown of trust_scores by most recent reason (v2.07, v5.04)."""
from __future__ import annotations

import sqlite3
from typing import Any


def top_trust_reasons(conn: sqlite3.Connection, *, limit: int = 20) -> list[dict[str, Any]]:
    """Return bounded aggregate stats grouped by trust_scores.reason."""
    lim = max(1, min(int(limit), 100))
    rows = conn.execute(
        """SELECT
               COALESCE(NULLIF(reason, ''), 'unspecified') AS reason,
               COUNT(*) AS pair_count,
               ROUND(AVG(trust), 2) AS avg_trust,
               ROUND(AVG(reliability), 2) AS avg_reliability,
               ROUND(AVG(grudge), 2) AS avg_grudge,
               MAX(last_updated_day) AS latest_day
           FROM trust_scores
           GROUP BY COALESCE(NULLIF(reason, ''), 'unspecified')
           ORDER BY pair_count DESC, reason ASC
           LIMIT ?""",
        (lim,),
    ).fetchall()
    return [
        {
            "reason": str(r["reason"]),
            "pair_count": int(r["pair_count"]),
            "avg_trust": float(r["avg_trust"]),
            "avg_reliability": float(r["avg_reliability"]),
            "avg_grudge": float(r["avg_grudge"]),
            "latest_day": int(r["latest_day"]),
        }
        for r in rows
    ]


def reasons_summary(conn: sqlite3.Connection, *, limit: int = 20) -> dict[str, Any]:
    """Summarize the dominant and highest-grudge trust update reasons."""
    reasons = top_trust_reasons(conn, limit=limit)
    grudge_candidates = [r for r in reasons if r["avg_grudge"] > 0.0]
    top_grudge = (
        max(grudge_candidates, key=lambda r: (r["avg_grudge"], r["pair_count"]))
        if grudge_candidates
        else None
    )
    return {
        "total_reasons": len(reasons),
        "total_pairs": sum(r["pair_count"] for r in reasons),
        "top_reason": reasons[0] if reasons else None,
        "top_grudge_reason": top_grudge,
        "reasons": reasons,
    }
