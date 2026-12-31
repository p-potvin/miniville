"""Unified bounded SQLite town relations briefing for TV/API/CLI (v2.67, v5.22, v5.30)."""
from __future__ import annotations

import sqlite3
from typing import Any

from . import (
    gossip_pulse,
    trust_coalitions,
    trust_cohesion,
    trust_distribution,
    trust_dormant,
    trust_history,
    trust_isolated,
    trust_leaderboard,
    trust_polarity,
    trust_reach,
    trust_recent,
)


def relations_brief(conn: sqlite3.Connection, *, limit: int = 5) -> dict[str, Any]:
    """Assemble a compact, bounded town-wide relational briefing in SQLite."""
    lim = max(1, min(int(limit), 20))
    civic_backing = None
    try:
        from . import civic_guarantees
        civic_backing = civic_guarantees.guarantees_summary(conn)
    except Exception:
        pass
    gossip_buzz = []
    try:
        gossip_buzz = gossip_pulse.gossip_reputation_pulse(conn, limit=lim)
    except Exception:
        pass
    return {
        "cohesion": trust_cohesion.town_cohesion(conn),
        "distribution": trust_distribution.trust_histogram(conn),
        "top_coalitions": trust_coalitions.shared_rival_coalitions(conn, limit=lim),
        "top_polarizing": trust_polarity.polarizing_residents(conn, limit=lim),
        "dormant_ties": trust_dormant.dormant_ties(conn, limit=lim),
        "civic_backing": civic_backing,
        "gossip_buzz": gossip_buzz,
    }


def relations_brief_headlines(conn: sqlite3.Connection, *, limit: int = 5) -> list[str]:
    """Return a compact list of non-empty observer headlines for the relations brief."""
    lim = max(1, min(int(limit), 20))
    candidates = [
        trust_cohesion.cohesion_status(conn)["headline"],
        trust_history.history_headline(conn, limit=max(lim, 14)),
        trust_leaderboard.leaderboard_headline(conn, limit=lim),
        gossip_pulse.gossip_buzz_headline(conn, limit=lim),
        trust_coalitions.coalition_headline(conn, limit=lim),
        trust_polarity.polarity_headline(conn, limit=lim),
        trust_dormant.dormant_headline(conn, limit=lim),
        trust_isolated.isolation_headline(conn, limit=lim),
        trust_reach.reach_headline(conn, limit=lim),
        trust_recent.recent_changes_headline(conn, limit=lim),
    ]
    return [h for h in candidates if h]
