"""Unified Cross-System Civic Reputation & Election Signal (v2.99).

Aggregates real actions across pre-existing town systems into a bounded,
SQLite-first civic record used by ``politics.py`` elections, API, and CLI:
- ``civic_guarantees`` (`loan_cosign`, `peace_bond` within last 90 days)
- ``reconciliation_truces`` (brokered peacemaking)
- ``fire_brigade`` (`rescues_count`, `drills_completed`)
- ``trust_scores`` (direct voter -> candidate trust/grudge tilt)
- ``outside_world_log`` (regional supply/price mood context)

All queries are indexed and bounded (O(1) RAM, zero in-memory graphs).
"""
from __future__ import annotations

import sqlite3
from typing import Any

WINDOW_DAYS = 90
MAX_CIVIC_BONUS = 2.0
MAX_TRUST_TILT = 1.25


def _table_exists(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=? LIMIT 1",
        (name,),
    ).fetchone()
    return row is not None


def _current_day(conn: sqlite3.Connection) -> int:
    try:
        row = conn.execute("SELECT MAX(day) AS d FROM outside_world_log").fetchone()
        if row and row["d"] is not None:
            return int(row["d"])
    except sqlite3.OperationalError:
        pass
    try:
        row = conn.execute("SELECT MAX(day) AS d FROM civic_guarantees").fetchone()
        if row and row["d"] is not None:
            return int(row["d"])
    except sqlite3.OperationalError:
        pass
    return 0


def market_mood_context(conn: sqlite3.Connection) -> dict[str, Any]:
    """Return latest outside-world supply/price & hardship mood affecting civic sentiment."""
    hardship_strain = 0
    if _table_exists(conn, "hardship_events"):
        latest_h = conn.execute("SELECT MAX(day) AS d FROM hardship_events").fetchone()
        if latest_h and latest_h["d"] is not None:
            cutoff_h = int(latest_h["d"]) - 14
            hrow = conn.execute(
                "SELECT COUNT(*) AS n FROM hardship_events "
                "WHERE kind IN ('price_squeeze', 'feud_flareup') AND day >= ?",
                (cutoff_h,),
            ).fetchone()
            if hrow:
                hardship_strain = int(hrow["n"] or 0)
    if not _table_exists(conn, "outside_world_log"):
        return {
            "supply_index": 1.0,
            "price_multiplier": 1.0,
            "freight_status": "unknown",
            "hardship_strain_count": hardship_strain,
            "strained": bool(hardship_strain > 0),
        }
    row = conn.execute(
        "SELECT supply_index, price_multiplier, freight_status FROM outside_world_log "
        "ORDER BY day DESC LIMIT 1"
    ).fetchone()
    if not row:
        return {
            "supply_index": 1.0,
            "price_multiplier": 1.0,
            "freight_status": "unknown",
            "hardship_strain_count": hardship_strain,
            "strained": bool(hardship_strain > 0),
        }
    supply = float(row["supply_index"])
    price = float(row["price_multiplier"])
    status = str(row["freight_status"])
    return {
        "supply_index": supply,
        "price_multiplier": price,
        "freight_status": status,
        "hardship_strain_count": hardship_strain,
        "strained": bool(supply < 0.90 or status in ("delayed", "halted") or hardship_strain > 0),
    }


def civic_record(conn: sqlite3.Connection, agent_id: int, *, day: int | None = None) -> dict[str, Any]:
    """Compute a single resident's bounded cross-system civic reputation record."""
    aid = int(agent_id)
    ref_day = int(day) if day is not None else _current_day(conn)
    cutoff = ref_day - WINDOW_DAYS

    loans_backed = 0
    peace_bonds = 0
    if _table_exists(conn, "civic_guarantees"):
        row = conn.execute(
            """
            SELECT
                COALESCE(SUM(CASE WHEN kind = 'loan_cosign' THEN 1 ELSE 0 END), 0) AS lb,
                COALESCE(SUM(CASE WHEN kind = 'peace_bond' THEN 1 ELSE 0 END), 0) AS pb
            FROM civic_guarantees
            WHERE guarantor_id = ? AND day >= ?
            """,
            (aid, cutoff),
        ).fetchone()
        if row:
            loans_backed = int(row["lb"])
            peace_bonds = int(row["pb"])

    truces_brokered = 0
    if _table_exists(conn, "reconciliation_truces"):
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM reconciliation_truces WHERE mediator_id = ? AND day >= ?",
            (aid, cutoff),
        ).fetchone()
        if row:
            truces_brokered = int(row["n"])

    rescues = 0
    drills = 0
    if _table_exists(conn, "fire_brigade"):
        row = conn.execute(
            "SELECT rescues_count, drills_completed FROM fire_brigade WHERE agent_id = ? LIMIT 1",
            (aid,),
        ).fetchone()
        if row:
            rescues = int(row["rescues_count"])
            drills = int(row["drills_completed"])

    reliefs_organized = 0
    if _table_exists(conn, "relief_drives"):
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM relief_drives WHERE organizer_agent_id = ? AND day >= ?",
            (aid, cutoff),
        ).fetchone()
        if row:
            reliefs_organized = int(row["n"])

    cases_presided = 0
    if _table_exists(conn, "court_cases"):
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM court_cases WHERE judge_id = ? AND day >= ?",
            (aid, cutoff),
        ).fetchone()
        if row:
            cases_presided = int(row["n"])

    broadcasts_hosted = 0
    if _table_exists(conn, "radio_broadcasts"):
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM radio_broadcasts WHERE host_id = ? AND day >= ?",
            (aid, cutoff),
        ).fetchone()
        if row:
            broadcasts_hosted = int(row["n"])

    projects_sponsored = 0
    if _table_exists(conn, "civic_projects"):
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM civic_projects WHERE sponsor_id = ? AND status = 'completed'",
            (aid,),
        ).fetchone()
        if row:
            projects_sponsored = int(row["n"])

    pantry_splits_given = 0
    if _table_exists(conn, "hardship_events"):
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM hardship_events "
            "WHERE kind = 'pantry_split' AND a_id = ? AND day >= ?",
            (aid, cutoff),
        ).fetchone()
        if row:
            pantry_splits_given = int(row["n"])

    gossip_tilt = 0.0
    if _table_exists(conn, "gossip_items"):
        row = conn.execute(
            """SELECT
                 COALESCE(SUM(CASE WHEN sentiment = 'positive' THEN 1 ELSE 0 END), 0) AS pos,
                 COALESCE(SUM(CASE WHEN sentiment = 'negative' THEN 1 ELSE 0 END), 0) AS neg
               FROM gossip_items
               WHERE subject_id = ? AND day >= ?""",
            (aid, cutoff),
        ).fetchone()
        if row:
            gossip_tilt = max(-0.30, min(0.30, (int(row["pos"]) - int(row["neg"])) * 0.08))

    loan_defaults = 0
    if _table_exists(conn, "loans"):
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM loans WHERE borrower_id = ? AND status = 'defaulted'",
            (aid,),
        ).fetchone()
        if row:
            loan_defaults = int(row["n"])

    court_penalties = 0
    if _table_exists(conn, "court_cases"):
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM court_cases "
            "WHERE defendant_id = ? AND verdict IN ('restitution_ordered', 'community_service') "
            "AND day >= ?",
            (aid, cutoff),
        ).fetchone()
        if row:
            court_penalties = int(row["n"])

    scandal_penalty = min(1.05, loan_defaults * 0.35) + min(0.75, court_penalties * 0.25)

    raw_bonus = (
        gossip_tilt
        + min(pantry_splits_given, 3) * 0.35
        + projects_sponsored * 0.35
        + broadcasts_hosted * 0.15
        + cases_presided * 0.20
        + reliefs_organized * 0.45
        + loans_backed * 0.40
        + peace_bonds * 0.35
        + truces_brokered * 0.25
        + rescues * 0.25
        + min(drills, 5) * 0.05
        - scandal_penalty
    )
    civic_bonus = round(max(-1.80, min(MAX_CIVIC_BONUS, raw_bonus)), 3)

    return {
        "agent_id": aid,
        "loans_backed": loans_backed,
        "peace_bonds": peace_bonds,
        "truces_brokered": truces_brokered,
        "brigade_rescues": rescues,
        "brigade_drills": drills,
        "reliefs_organized": reliefs_organized,
        "cases_presided": cases_presided,
        "broadcasts_hosted": broadcasts_hosted,
        "projects_sponsored": projects_sponsored,
        "pantry_splits_given": pantry_splits_given,
        "loan_defaults": loan_defaults,
        "court_penalties": court_penalties,
        "gossip_tilt": round(gossip_tilt, 3),
        "civic_bonus": civic_bonus,
    }


def voter_trust_tilt(conn: sqlite3.Connection, voter_id: int, candidate_id: int) -> float:
    """Return bounded election score tilt from ``trust_scores`` (voter -> candidate)."""
    if not _table_exists(conn, "trust_scores"):
        return 0.0
    row = conn.execute(
        "SELECT trust, grudge FROM trust_scores WHERE a_id = ? AND b_id = ? LIMIT 1",
        (int(voter_id), int(candidate_id)),
    ).fetchone()
    if not row:
        return 0.0
    trust = float(row["trust"])
    grudge = float(row["grudge"])
    tilt = ((trust - 50.0) / 40.0) - (grudge / 45.0)
    return max(-MAX_TRUST_TILT, min(MAX_TRUST_TILT, tilt))


def candidate_civic_cards(
    conn: sqlite3.Connection,
    *,
    limit: int = 12,
    day: int | None = None,
) -> list[dict[str, Any]]:
    """Rank living adults by combined civic bonus and standing."""
    lim = max(1, min(int(limit), 50))
    ref_day = int(day) if day is not None else _current_day(conn)
    rows = conn.execute(
        """
        SELECT id, name, COALESCE(standing, 0) AS standing
        FROM agents
        WHERE alive = 1 AND is_child = 0
        ORDER BY COALESCE(standing, 0) DESC, id ASC
        LIMIT ?
        """,
        (max(lim * 2, 24),),
    ).fetchall()
    cards: list[dict[str, Any]] = []
    for r in rows:
        rec = civic_record(conn, int(r["id"]), day=ref_day)
        rec["name"] = str(r["name"])
        rec["standing"] = int(r["standing"])
        cards.append(rec)
    cards.sort(key=lambda x: (-x["civic_bonus"], -x["standing"], x["agent_id"]))
    return cards[:lim]
