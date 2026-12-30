"""Single-pass SQLite town cohesion & social health pulse (v2.47, v5.05)."""
from __future__ import annotations

import sqlite3
from typing import Any


def town_cohesion(conn: sqlite3.Connection) -> dict[str, Any]:
    """Return a single-pass social cohesion summary across living trust_scores edges."""
    row = conn.execute(
        """SELECT
               COUNT(*) AS living_pairs,
               AVG(t.trust) AS avg_trust,
               AVG(t.reliability) AS avg_reliability,
               AVG(t.grudge) AS avg_grudge,
               SUM(CASE WHEN t.trust >= 60.0 THEN 1 ELSE 0 END) AS high_trust_pairs,
               SUM(CASE WHEN t.grudge >= 10.0 THEN 1 ELSE 0 END) AS grudge_pairs
           FROM trust_scores t
           JOIN agents a1 ON a1.id = t.a_id
           JOIN agents a2 ON a2.id = t.b_id
           WHERE a1.alive = 1 AND a2.alive = 1"""
    ).fetchone()
    pairs = int(row["living_pairs"] or 0)
    if pairs == 0:
        return {
            "living_pairs": 0,
            "cohesion_score": 50.0,
            "avg_trust": 50.0,
            "avg_reliability": 50.0,
            "avg_grudge": 0.0,
            "high_trust_share": 0.0,
            "grudge_share": 0.0,
        }
    avg_trust = float(row["avg_trust"])
    avg_rel = float(row["avg_reliability"])
    avg_grudge = float(row["avg_grudge"])
    cohesion = max(0.0, min(100.0, (avg_trust * 0.55) + (avg_rel * 0.45) - (avg_grudge * 0.6)))
    return {
        "living_pairs": pairs,
        "cohesion_score": round(cohesion, 2),
        "avg_trust": round(avg_trust, 2),
        "avg_reliability": round(avg_rel, 2),
        "avg_grudge": round(avg_grudge, 2),
        "high_trust_share": round(int(row["high_trust_pairs"] or 0) / pairs, 4),
        "grudge_share": round(int(row["grudge_pairs"] or 0) / pairs, 4),
    }


def cohesion_status(conn: sqlite3.Connection) -> dict[str, Any]:
    """Classify the town's social climate with a concise status headline."""
    data = town_cohesion(conn)
    score = data["cohesion_score"]
    grudge_share = data["grudge_share"]
    if score < 45.0 or grudge_share >= 0.25:
        climate = "strained"
    elif score >= 65.0:
        climate = "cohesive"
    else:
        climate = "steady"
    headline = (
        f"Town climate: {climate} ({score:.1f}/100 cohesion, "
        f"{grudge_share:.0%} grudge share)"
    )
    return {
        **data,
        "climate": climate,
        "headline": headline,
    }
