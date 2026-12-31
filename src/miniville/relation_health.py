"""Social Cohesion, Polarization & Footprint Health Metrics (v1.23, v5.32).

Zero new tables, strictly bounded SQLite aggregate queries giving a fast
health snapshot of the relational layer (including row counts so memory and
database size stay easy to monitor over multi-decade simulations).
"""
from __future__ import annotations

import sqlite3
from typing import Any


def _safe_scalar(conn: sqlite3.Connection, sql: str, params: tuple[Any, ...] = (), default: Any = 0) -> Any:
    try:
        row = conn.execute(sql, params).fetchone()
        return row[0] if row and row[0] is not None else default
    except sqlite3.OperationalError:
        return default


def social_health_metrics(conn: sqlite3.Connection) -> dict[str, Any]:
    """Compute village-wide trust, polarization, and SQLite row-count metrics."""
    living_adults = int(_safe_scalar(
        conn, "SELECT COUNT(*) FROM agents WHERE alive = 1 AND is_child = 0", default=0
    ))
    trust_rows = int(_safe_scalar(conn, "SELECT COUNT(*) FROM trust_scores", default=0))
    rel_rows = int(_safe_scalar(conn, "SELECT COUNT(*) FROM relationships", default=0))
    gossip_rows = int(_safe_scalar(conn, "SELECT COUNT(*) FROM gossip_items", default=0))
    intro_rows = int(_safe_scalar(conn, "SELECT COUNT(*) FROM social_introductions", default=0))
    truce_rows = int(_safe_scalar(conn, "SELECT COUNT(*) FROM reconciliation_truces", default=0))
    aid_rows = int(_safe_scalar(conn, "SELECT COUNT(*) FROM mutual_aid_events", default=0))
    hardship_rows = int(_safe_scalar(conn, "SELECT COUNT(*) FROM hardship_events", default=0))
    hardship_shared_cents = int(_safe_scalar(conn, "SELECT COALESCE(SUM(amount_cents), 0) FROM hardship_events", default=0))
    latest_hday = _safe_scalar(conn, "SELECT MAX(day) FROM hardship_events", default=None)
    hardship_7d = int(_safe_scalar(
        conn, "SELECT COUNT(*) FROM hardship_events WHERE day > ?", (int(latest_hday) - 7,), default=0
    )) if latest_hday is not None else 0

    avg_trust = round(float(_safe_scalar(conn, "SELECT AVG(trust) FROM trust_scores", default=50.0)), 2)
    avg_rel = round(float(_safe_scalar(conn, "SELECT AVG(reliability) FROM trust_scores", default=50.0)), 2)
    grudge_pairs = int(_safe_scalar(conn, "SELECT COUNT(*) FROM trust_scores WHERE grudge > 0", default=0))
    strong_trust_pairs = int(_safe_scalar(conn, "SELECT COUNT(*) FROM trust_scores WHERE trust >= 65.0", default=0))

    latest_cday = _safe_scalar(conn, "SELECT MAX(day) FROM social_cliques", default=None)
    clique_count = 0
    clique_members = 0
    if latest_cday is not None:
        clique_count = int(_safe_scalar(
            conn, "SELECT COUNT(*) FROM social_cliques WHERE day = ?", (int(latest_cday),), default=0
        ))
        clique_members = int(_safe_scalar(
            conn,
            """SELECT COUNT(DISTINCT cm.agent_id)
               FROM clique_members cm
               JOIN social_cliques sc ON sc.id = cm.clique_id
               WHERE sc.day = ?""",
            (int(latest_cday),),
            default=0,
        ))

    grudge_ratio = round(grudge_pairs / trust_rows, 3) if trust_rows else 0.0
    polarization = round((grudge_pairs + strong_trust_pairs) / trust_rows, 3) if trust_rows else 0.0
    clique_coverage = round(clique_members / living_adults, 3) if living_adults else 0.0

    # Simple 0..100 cohesion index: rewards trust & clique coverage, penalizes grudges.
    cohesion_score = round(
        max(0.0, min(100.0, (avg_trust * 0.6) + (clique_coverage * 40.0) - (grudge_ratio * 35.0))),
        1,
    )

    active_boycotts = int(_safe_scalar(conn, "SELECT COUNT(*) FROM boycotts", default=0))
    latest_gday = _safe_scalar(conn, "SELECT MAX(day) FROM gossip_items", default=None)
    gossip_7d = int(_safe_scalar(
        conn, "SELECT COUNT(*) FROM gossip_items WHERE day > ?", (int(latest_gday) - 7,), default=0
    )) if latest_gday is not None else 0

    guarantee_rows = int(_safe_scalar(conn, "SELECT COUNT(*) FROM civic_guarantees", default=0))
    court_rows = int(_safe_scalar(conn, "SELECT COUNT(*) FROM court_cases", default=0))
    latest_cg_day = _safe_scalar(conn, "SELECT MAX(day) FROM civic_guarantees", default=None)
    guarantees_7d = int(_safe_scalar(
        conn, "SELECT COUNT(*) FROM civic_guarantees WHERE day > ?", (int(latest_cg_day) - 7,), default=0
    )) if latest_cg_day is not None else 0

    active_mentorships = int(_safe_scalar(conn, "SELECT COUNT(*) FROM mentorships WHERE status = 'active'", default=0))
    graduated_mentorships = int(_safe_scalar(conn, "SELECT COUNT(*) FROM mentorships WHERE status = 'graduated'", default=0))
    rivalry_rows = int(_safe_scalar(conn, "SELECT COUNT(*) FROM clique_rivalries", default=0))

    return {
        "active_mentorships": active_mentorships,
        "guarantees_7d": guarantees_7d,
        "living_adults": living_adults,
        "active_boycotts": active_boycotts,
        "gossip_items_7d": gossip_7d,
        "avg_trust": avg_trust,
        "avg_reliability": avg_rel,
        "grudge_pairs": grudge_pairs,
        "strong_trust_pairs": strong_trust_pairs,
        "grudge_ratio": grudge_ratio,
        "polarization_index": polarization,
        "clique_count": clique_count,
        "clique_coverage": clique_coverage,
        "cohesion_score": cohesion_score,
        "hardship_events_7d": hardship_7d,
        "hardship_shared_cents": hardship_shared_cents,
        "table_rows": {
            "relationships": rel_rows,
            "trust_scores": trust_rows,
            "social_introductions": intro_rows,
            "gossip_items": gossip_rows,
            "reconciliation_truces": truce_rows,
            "mutual_aid_events": aid_rows,
            "hardship_events": hardship_rows,
            "civic_guarantees": guarantee_rows,
            "court_cases": court_rows,
            "mentorships_graduated": graduated_mentorships,
            "clique_rivalries": rivalry_rows,
        },
    }


def health_headline(conn: sqlite3.Connection) -> str:
    """Return a concise one-line pulse of village social health."""
    m = social_health_metrics(conn)
    boycott_note = f", {m['active_boycotts']} boycott(s)" if m["active_boycotts"] else ""
    return (
        f"Town health: {m['cohesion_score']}/100 cohesion "
        f"(avg trust {m['avg_trust']}, grudges {m['grudge_ratio']:.0%}, "
        f"clique coverage {m['clique_coverage']:.0%}{boycott_note})."
    )
