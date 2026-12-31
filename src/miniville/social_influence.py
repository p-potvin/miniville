"""Trust-Weighted Social Capital & Village Pillars (v1.31, v5.31).

Zero new tables, strictly bounded SQLite read-only scoring that measures each
resident's relational standing from lived actions:
- Incoming high-trust bonds (`trust >= 60.0`)
- Truces mediated (`reconciliation_truces`)
- Mutual aid given (`mutual_aid_events`)
Returns the top village pillars (LIMIT <= 10) for TV, API, and CLI.
"""
from __future__ import annotations

import sqlite3
from typing import Any


def _safe_map(conn: sqlite3.Connection, sql: str, params: tuple[Any, ...] = ()) -> dict[int, float]:
    try:
        return {int(r[0]): float(r[1]) for r in conn.execute(sql, params).fetchall()}
    except sqlite3.OperationalError:
        return {}


def top_social_pillars(conn: sqlite3.Connection, limit: int = 10) -> list[dict[str, Any]]:
    """Return up to `limit` living adult residents ranked by relational social capital."""
    cap = max(1, min(limit, 25))
    trust_counts = _safe_map(
        conn,
        """
        SELECT b_id, COUNT(*) AS n
        FROM trust_scores
        WHERE trust >= 60.0
        GROUP BY b_id
        ORDER BY n DESC
        LIMIT 60
        """,
    )
    truce_counts = _safe_map(
        conn,
        """
        SELECT mediator_id, COUNT(*) AS n
        FROM reconciliation_truces
        GROUP BY mediator_id
        ORDER BY n DESC
        LIMIT 60
        """,
    )
    aid_counts = _safe_map(
        conn,
        """
        SELECT helper_id, COUNT(*) AS n
        FROM mutual_aid_events
        GROUP BY helper_id
        ORDER BY n DESC
        LIMIT 60
        """,
    )

    pantry_counts = _safe_map(
        conn,
        """
        SELECT a_id, COUNT(*) AS n
        FROM hardship_events
        WHERE kind = 'pantry_split' AND a_id IS NOT NULL
        GROUP BY a_id
        ORDER BY n DESC
        LIMIT 60
        """,
    )

    default_counts = _safe_map(
        conn,
        """
        SELECT borrower_id, COUNT(*) AS n
        FROM loans
        WHERE status = 'defaulted'
        GROUP BY borrower_id
        LIMIT 60
        """,
    )

    civic_counts = _safe_map(
        conn,
        """
        SELECT guarantor_id, COUNT(*) AS n
        FROM civic_guarantees
        WHERE kind IN ('loan_cosign', 'peace_bond')
        GROUP BY guarantor_id
        ORDER BY n DESC
        LIMIT 60
        """,
    )
    rescue_counts = _safe_map(
        conn,
        """
        SELECT agent_id, rescues_count
        FROM fire_brigade
        WHERE rescues_count > 0
        ORDER BY rescues_count DESC
        LIMIT 60
        """,
    )
    mentor_counts = _safe_map(
        conn,
        """
        SELECT mentor_id, COUNT(*) AS n
        FROM mentorships
        WHERE status = 'graduated'
        GROUP BY mentor_id
        ORDER BY n DESC
        LIMIT 60
        """,
    )

    candidate_ids = list(
        set(trust_counts)
        | set(truce_counts)
        | set(aid_counts)
        | set(pantry_counts)
        | set(civic_counts)
        | set(rescue_counts)
        | set(mentor_counts)
    )
    if not candidate_ids:
        return []

    placeholders = ",".join("?" for _ in candidate_ids)
    agents = conn.execute(
        f"SELECT id, name, standing FROM agents WHERE alive = 1 AND is_child = 0 AND id IN ({placeholders})",
        tuple(candidate_ids),
    ).fetchall()

    ranked: list[dict[str, Any]] = []
    for ag in agents:
        aid = int(ag["id"])
        trusted_by = int(trust_counts.get(aid, 0))
        truces = int(truce_counts.get(aid, 0))
        aid_given = int(aid_counts.get(aid, 0))
        pantry_given = int(pantry_counts.get(aid, 0))
        civic_backings = int(civic_counts.get(aid, 0))
        brigade_rescues = int(rescue_counts.get(aid, 0))
        mentorships_graduated = int(mentor_counts.get(aid, 0))
        civic_bonus = (
            min(9.0, civic_backings * 3.0)
            + min(7.5, brigade_rescues * 2.5)
            + min(6.0, mentorships_graduated * 2.0)
        )
        loan_defaults = int(default_counts.get(aid, 0))
        penalty = min(9.0, loan_defaults * 3.0)
        score = round(
            max(
                0.0,
                trusted_by * 2.0
                + truces * 4.0
                + aid_given * 3.5
                + pantry_given * 4.0
                + civic_bonus
                - penalty,
            ),
            1,
        )
        ranked.append({
            "agent_id": aid,
            "name": str(ag["name"]),
            "standing": float(ag["standing"] or 0.0),
            "trusted_by_count": trusted_by,
            "truces_mediated": truces,
            "aid_given_count": aid_given,
            "pantry_splits_given": pantry_given,
            "civic_backings": civic_backings,
            "brigade_rescues": brigade_rescues,
            "mentorships_graduated": mentorships_graduated,
            "loan_defaults": loan_defaults,
            "social_capital": score,
        })

    ranked.sort(key=lambda x: (-x["social_capital"], -x["standing"], x["agent_id"]))
    return ranked[:cap]


def social_pillars_headline(conn: sqlite3.Connection, limit: int = 5) -> str | None:
    """Return a concise observer headline spotlighting the top village pillar."""
    pillars = top_social_pillars(conn, limit=limit)
    if not pillars:
        return None
    top = pillars[0]
    parts = [f"{top['trusted_by_count']} trusted"]
    if top["truces_mediated"]:
        parts.append(f"{top['truces_mediated']} truce(s)")
    if top["aid_given_count"]:
        parts.append(f"{top['aid_given_count']} aid gift(s)")
    if top["brigade_rescues"]:
        parts.append(f"{top['brigade_rescues']} rescue(s)")
    return (
        f"Village pillar: {top['name']} "
        f"(social capital {top['social_capital']}, {', '.join(parts)})."
    )
