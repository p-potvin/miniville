"""Asymmetric Trust & Betrayal Risk Detector (v1.44, v5.09).

Zero new tables, strictly bounded SQLite self-join (`LIMIT <= 15`) spotting
sharp one-sided trust imbalances where resident A trusts B markedly more
than B trusts A (or where B secretly harbors a grudge). Useful for emergent
storytelling, TV hooks, API dashboards, and CLI inspection.
"""
from __future__ import annotations

import sqlite3
from typing import Any

MIN_GAP = 15.0


def find_trust_asymmetries(conn: sqlite3.Connection, limit: int = 10) -> list[dict[str, Any]]:
    """Return up to `limit` sharpest asymmetric trust pairs."""
    cap = max(1, min(limit, 25))
    try:
        rows = conn.execute(
            """
            SELECT t1.a_id AS truster_id,
                   a.name AS truster_name,
                   t1.b_id AS target_id,
                   b.name AS target_name,
                   t1.trust AS a_trusts_b,
                   COALESCE(t2.trust, 50.0) AS b_trusts_a,
                   COALESCE(t2.grudge, 0.0) AS b_grudge,
                   ROUND(t1.trust - COALESCE(t2.trust, 50.0), 1) AS trust_gap
            FROM trust_scores t1
            LEFT JOIN trust_scores t2 ON t2.a_id = t1.b_id AND t2.b_id = t1.a_id
            JOIN agents a ON a.id = t1.a_id AND a.alive = 1
            JOIN agents b ON b.id = t1.b_id AND b.alive = 1
            WHERE (t1.trust - COALESCE(t2.trust, 50.0)) >= ?
            ORDER BY trust_gap DESC, b_grudge DESC
            LIMIT ?
            """,
            (MIN_GAP, cap),
        ).fetchall()
    except sqlite3.OperationalError:
        return []

    out: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        item["summary"] = (
            f"{item['truster_name']} trusts {item['target_name']} "
            f"({item['a_trusts_b']:.0f} vs {item['b_trusts_a']:.0f}, gap +{item['trust_gap']:.0f})."
        )
        out.append(item)
    return out


def betrayal_risk_summary(conn: sqlite3.Connection, limit: int = 10) -> dict[str, Any]:
    """Summarize sharp trust asymmetries and flag pairs with a secret reverse grudge."""
    items = find_trust_asymmetries(conn, limit=limit)
    secret_grudges = sum(1 for it in items if float(it.get("b_grudge") or 0.0) >= 5.0)
    return {
        "total": len(items),
        "secret_grudge_count": secret_grudges,
        "top_risk": items[0] if items else None,
        "pairs": items,
    }


def betrayal_headline(conn: sqlite3.Connection, limit: int = 10) -> str | None:
    """Return a concise observer headline for the sharpest asymmetric trust pair."""
    summary = betrayal_risk_summary(conn, limit=limit)
    top = summary.get("top_risk")
    if not top:
        return None
    suffix = (
        f" (secret grudge {top['b_grudge']:.0f})"
        if float(top.get("b_grudge") or 0.0) >= 5.0
        else ""
    )
    return (
        f"Lopsided trust: {top['truster_name']} -> {top['target_name']} "
        f"(+{top['trust_gap']:.0f} gap{suffix})."
    )
