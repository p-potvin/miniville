"""Bounded SQLite detector for high-trust, low-reliability fragile ties (v2.79, v5.25)."""
from __future__ import annotations

import sqlite3
from typing import Any


def fragile_ties(
    conn: sqlite3.Connection,
    *,
    limit: int = 15,
    min_trust: float = 60.0,
    max_reliability: float = 45.0,
) -> list[dict[str, Any]]:
    """Find living ties where trust is high but reliability lags behind."""
    lim = max(1, min(int(limit), 50))
    t_floor = float(min_trust)
    r_cap = float(max_reliability)
    has_loans = bool(
        conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='loans'"
        ).fetchone()
    )
    loan_expr = (
        "CASE WHEN EXISTS (SELECT 1 FROM loans l "
        "WHERE l.status = 'defaulted' AND ((l.lender_id = t.a_id AND l.borrower_id = t.b_id) "
        "OR (l.lender_id = t.b_id AND l.borrower_id = t.a_id))) THEN 1 ELSE 0 END"
        if has_loans
        else "0"
    )
    rows = conn.execute(
        f"""SELECT
               a.id AS a_id,
               a.name AS a_name,
               b.id AS b_id,
               b.name AS b_name,
               ROUND(t.trust, 2) AS trust,
               ROUND(t.reliability, 2) AS reliability,
               ROUND(t.trust - t.reliability, 2) AS fragility_gap,
               {loan_expr} AS has_loan_default,
               COALESCE(t.reason, 'unspecified') AS reason
           FROM trust_scores t
           JOIN agents a ON a.id = t.a_id
           JOIN agents b ON b.id = t.b_id
           WHERE a.alive = 1 AND b.alive = 1
             AND t.trust >= ? AND t.reliability <= ?
           ORDER BY has_loan_default DESC, fragility_gap DESC, t.trust DESC, a.id ASC
           LIMIT ?""",
        (t_floor, r_cap, lim),
    ).fetchall()
    return [
        {
            "a_id": int(r["a_id"]),
            "a_name": str(r["a_name"]),
            "b_id": int(r["b_id"]),
            "b_name": str(r["b_name"]),
            "trust": float(r["trust"]),
            "reliability": float(r["reliability"]),
            "fragility_gap": float(r["fragility_gap"]),
            "has_loan_default": bool(r["has_loan_default"]),
            "reason": str(r["reason"]),
        }
        for r in rows
    ]


def fragile_summary(
    conn: sqlite3.Connection,
    *,
    limit: int = 15,
    min_trust: float = 60.0,
    max_reliability: float = 45.0,
) -> dict[str, Any]:
    """Summarize fragile high-trust/low-reliability ties and count loan defaults."""
    items = fragile_ties(conn, limit=limit, min_trust=min_trust, max_reliability=max_reliability)
    default_count = sum(1 for it in items if it.get("has_loan_default"))
    return {
        "total": len(items),
        "loan_default_count": default_count,
        "most_fragile": items[0] if items else None,
        "ties": items,
    }


def fragile_headline(
    conn: sqlite3.Connection,
    *,
    limit: int = 15,
    min_trust: float = 60.0,
    max_reliability: float = 45.0,
) -> str | None:
    """Return a concise observer headline for the most fragile tie."""
    summary = fragile_summary(
        conn, limit=limit, min_trust=min_trust, max_reliability=max_reliability
    )
    top = summary.get("most_fragile")
    if not top:
        return None
    loan_note = (
        f", {summary['loan_default_count']} loan default(s)"
        if int(summary.get("loan_default_count") or 0) > 0
        else ""
    )
    return (
        f"Fragile tie: {top['a_name']} -> {top['b_name']} "
        f"(gap {top['fragility_gap']:.0f}{loan_note})."
    )
