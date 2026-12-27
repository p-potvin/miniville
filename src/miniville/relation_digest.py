"""Unified Daily Relational Digest (v1.41).

Zero new tables, bounded read-only aggregator bundling the village's key
relational signals into one compact object or human-readable CLI report.
"""
from __future__ import annotations

import sqlite3
from typing import Any

from . import (
    household_solidarity,
    relation_alerts,
    relation_health,
    social_influence,
)


def build_relation_digest(conn: sqlite3.Connection) -> dict[str, Any]:
    """Return a compact, unified snapshot of relational health and highlights."""
    health = relation_health.social_health_metrics(conn)
    pillars = social_influence.top_social_pillars(conn, limit=3)
    solidarity = household_solidarity.solidarity_summary(conn)
    storylines = relation_alerts.relation_storylines(conn)
    return {
        "health": health,
        "top_pillars": pillars,
        "household_solidarity": {
            "count": solidarity["count"],
            "strongest": solidarity["strongest"],
            "most_strained": solidarity["most_strained"],
        },
        "headlines": storylines["headlines"],
    }


def format_relation_digest(digest: dict[str, Any]) -> str:
    """Render the unified relational digest as concise plain text."""
    h = digest["health"]
    lines = [
        f"Cohesion: {h['cohesion_score']}/100 | Avg trust: {h['avg_trust']} | Grudges: {h['grudge_pairs']} ({h['grudge_ratio']:.1%})",
        f"Cliques : {h['clique_count']} ({h['clique_coverage']:.1%} adult coverage) | Polarization: {h['polarization_index']}",
    ]
    if digest["top_pillars"]:
        names = ", ".join(f"{p['name']} ({p['social_capital']})" for p in digest["top_pillars"])
        lines.append(f"Pillars : {names}")
    hs = digest["household_solidarity"]
    if hs.get("strongest"):
        lines.append(f"Warmest : {hs['strongest']['household_name']} ({hs['strongest']['solidarity_score']})")
    if hs.get("most_strained"):
        lines.append(f"Strained: {hs['most_strained']['household_name']} ({hs['most_strained']['solidarity_score']})")
    if digest["headlines"]:
        lines.append("Headlines:")
        for hl in digest["headlines"]:
            lines.append(f"  - {hl}")
    return "\n".join(lines)
