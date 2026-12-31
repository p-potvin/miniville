"""Per-Resident Relational Dossier (v1.21, v5.38).

Zero new tables, strictly `LIMIT`-bounded indexed SQLite queries returning a
compact snapshot of any resident's social standing:
- Current `social_cliques` membership (if any)
- Top 5 trusted allies (`trust_scores` outgoing & incoming)
- Active grudges (up to 5)
- Recent gossip involving them (up to 5)
- Recent mutual-aid events (given or received, up to 5)
"""
from __future__ import annotations

import sqlite3
from typing import Any


def _safe_all(conn: sqlite3.Connection, sql: str, params: tuple[Any, ...]) -> list[dict[str, Any]]:
    try:
        return [dict(row) for row in conn.execute(sql, params).fetchall()]
    except sqlite3.OperationalError:
        return []


def resident_dossier(conn: sqlite3.Connection, agent_id: int, limit: int = 5) -> dict[str, Any] | None:
    """Return a bounded relational dossier for `agent_id`, or None if absent."""
    row = conn.execute(
        "SELECT id, name, standing, household_id, alive FROM agents WHERE id = ?",
        (agent_id,),
    ).fetchone()
    if not row:
        return None
    agent = dict(row)

    cliques = _safe_all(
        conn,
        """
        SELECT sc.id, sc.name, sc.size, sc.avg_affinity, sc.avg_trust
        FROM clique_members cm
        JOIN social_cliques sc ON sc.id = cm.clique_id
        WHERE cm.agent_id = ?
        ORDER BY sc.day DESC, sc.size DESC
        LIMIT 3
        """,
        (agent_id,),
    )

    trusted_by_agent = _safe_all(
        conn,
        """
        SELECT t.b_id AS agent_id, a.name, t.trust, t.reliability, t.grudge, t.reason
        FROM trust_scores t
        JOIN agents a ON a.id = t.b_id
        WHERE t.a_id = ?
        ORDER BY t.trust DESC, t.reliability DESC
        LIMIT ?
        """,
        (agent_id, limit),
    )

    trusts_agent = _safe_all(
        conn,
        """
        SELECT t.a_id AS agent_id, a.name, t.trust, t.reliability, t.grudge, t.reason
        FROM trust_scores t
        JOIN agents a ON a.id = t.a_id
        WHERE t.b_id = ?
        ORDER BY t.trust DESC, t.reliability DESC
        LIMIT ?
        """,
        (agent_id, limit),
    )

    active_grudges = _safe_all(
        conn,
        """
        SELECT CASE WHEN t.a_id = ? THEN 'holds' ELSE 'receives' END AS direction,
               CASE WHEN t.a_id = ? THEN t.b_id ELSE t.a_id END AS other_id,
               a.name AS other_name, t.grudge, t.trust, t.reason
        FROM trust_scores t
        JOIN agents a ON a.id = CASE WHEN t.a_id = ? THEN t.b_id ELSE t.a_id END
        WHERE (t.a_id = ? OR t.b_id = ?) AND t.grudge > 0
        ORDER BY t.grudge DESC
        LIMIT ?
        """,
        (agent_id, agent_id, agent_id, agent_id, agent_id, limit),
    )

    recent_gossip = _safe_all(
        conn,
        """
        SELECT day, sentiment, reach_count, summary
        FROM gossip_items
        WHERE source_id = ? OR subject_id = ?
        ORDER BY day DESC, id DESC
        LIMIT ?
        """,
        (agent_id, agent_id, limit),
    )

    mutual_aid = _safe_all(
        conn,
        """
        SELECT day, amount_cents, summary,
               CASE WHEN helper_id = ? THEN 'given' ELSE 'received' END AS direction
        FROM mutual_aid_events
        WHERE helper_id = ? OR recipient_id = ?
        ORDER BY day DESC, id DESC
        LIMIT ?
        """,
        (agent_id, agent_id, agent_id, limit),
    )

    hardship_history = _safe_all(
        conn,
        """
        SELECT day, kind, amount_cents, trigger, summary,
               CASE WHEN a_id = ? THEN 'actor' ELSE 'recipient' END AS role
        FROM hardship_events
        WHERE a_id = ? OR b_id = ?
        ORDER BY day DESC, id DESC
        LIMIT ?
        """,
        (agent_id, agent_id, agent_id, limit),
    )

    rep_rows = _safe_all(
        conn,
        """
        SELECT
            COALESCE(SUM(CASE WHEN sentiment = 'positive' THEN 1 ELSE 0 END), 0) AS pos,
            COALESCE(SUM(CASE WHEN sentiment = 'negative' THEN 1 ELSE 0 END), 0) AS neg
        FROM gossip_items
        WHERE subject_id = ?
        """,
        (agent_id,),
    )
    pos_g = int(rep_rows[0]["pos"]) if rep_rows else 0
    neg_g = int(rep_rows[0]["neg"]) if rep_rows else 0
    gossip_reputation = {"positive": pos_g, "negative": neg_g, "net": pos_g - neg_g}

    civic_history = _safe_all(
        conn,
        """
        SELECT day, kind, amount_cents, summary,
               CASE WHEN guarantor_id = ? THEN 'guarantor' ELSE 'beneficiary' END AS role
        FROM civic_guarantees
        WHERE guarantor_id = ? OR beneficiary_id = ?
        ORDER BY day DESC, id DESC
        LIMIT ?
        """,
        (agent_id, agent_id, agent_id, limit),
    )

    court_history = _safe_all(
        conn,
        """
        SELECT day, kind, verdict, restitution_cents, fine_cents, summary,
               CASE WHEN judge_id = ? THEN 'judge'
                    WHEN plaintiff_id = ? THEN 'plaintiff'
                    ELSE 'defendant' END AS role
        FROM court_cases
        WHERE plaintiff_id = ? OR defendant_id = ? OR judge_id = ?
        ORDER BY day DESC, id DESC
        LIMIT ?
        """,
        (agent_id, agent_id, agent_id, agent_id, agent_id, limit),
    )

    mentorships = _safe_all(
        conn,
        """
        SELECT m.craft, m.lessons, m.target_lessons, m.status,
               CASE WHEN m.mentor_id = ? THEN 'mentor' ELSE 'apprentice' END AS role,
               CASE WHEN m.mentor_id = ? THEN m.apprentice_id ELSE m.mentor_id END AS other_id,
               a.name AS other_name
        FROM mentorships m
        JOIN agents a ON a.id = CASE WHEN m.mentor_id = ? THEN m.apprentice_id ELSE m.mentor_id END
        WHERE m.mentor_id = ? OR m.apprentice_id = ?
        ORDER BY m.status ASC, m.lessons DESC
        LIMIT ?
        """,
        (agent_id, agent_id, agent_id, agent_id, agent_id, limit),
    )

    return {
        "mentorships": mentorships,
        "civic_guarantees": civic_history,
        "court_history": court_history,
        "agent": agent,
        "cliques": cliques,
        "trusted_by_agent": trusted_by_agent,
        "trusts_agent": trusts_agent,
        "active_grudges": active_grudges,
        "recent_gossip": recent_gossip,
        "mutual_aid": mutual_aid,
        "hardship_history": hardship_history,
        "gossip_reputation": gossip_reputation,
    }


def dossier_headline(conn: sqlite3.Connection, agent_id: int, limit: int = 5) -> str | None:
    """Return a concise one-line relational summary for `agent_id`, or None if absent."""
    d = resident_dossier(conn, agent_id, limit=limit)
    if not d:
        return None
    ag = d["agent"]
    rep = d["gossip_reputation"]
    parts = [
        f"{len(d['trusts_agent'])} ally/allies",
        f"{len(d['active_grudges'])} grudge(s)",
        f"gossip net {rep['net']:+d}",
    ]
    if d["cliques"]:
        parts.append(f"circle: {d['cliques'][0]['name']}")
    if d["mentorships"]:
        parts.append(f"{len(d['mentorships'])} mentorship(s)")
    return f"{ag['name']} (standing {float(ag['standing'] or 0.0):.0f}): {', '.join(parts)}."
