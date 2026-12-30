"""Emergent Relation Storylines & Read-Only Digest (v1.17, v5.33).

Pure SQLite read-only synthesizer (zero new tables, zero in-memory graph)
that turns the low-RAM relational pipeline into concise story hooks for
the TV director, API, and CLI:
- Hottest unresolved grudge
- Most active mediator (peacemaker)
- Strongest cross-household alliance
- Biggest recent gossip ripple
- Latest mutual-aid act
"""
from __future__ import annotations

import sqlite3
from typing import Any


def _safe_one(conn: sqlite3.Connection, sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
    try:
        row = conn.execute(sql, params).fetchone()
        return dict(row) if row else None
    except sqlite3.OperationalError:
        return None


def relation_storylines(conn: sqlite3.Connection) -> dict[str, Any]:
    """Return a compact dictionary of active relational story hooks."""
    hottest_grudge = _safe_one(
        conn,
        """
        SELECT a.name AS a_name, b.name AS b_name, t.grudge, t.trust, t.reason
        FROM trust_scores t
        JOIN agents a ON a.id = t.a_id
        JOIN agents b ON b.id = t.b_id
        WHERE t.grudge > 0
        ORDER BY t.grudge DESC
        LIMIT 1
        """,
    )
    top_mediator = _safe_one(
        conn,
        """
        SELECT m.name AS mediator_name, COUNT(*) AS truces_brokered
        FROM reconciliation_truces r
        JOIN agents m ON m.id = r.mediator_id
        GROUP BY r.mediator_id
        ORDER BY truces_brokered DESC
        LIMIT 1
        """,
    )
    top_alliance = _safe_one(
        conn,
        """
        SELECT summary, bridge_links, avg_affinity, day
        FROM household_alliances
        ORDER BY day DESC, bridge_links DESC, avg_affinity DESC
        LIMIT 1
        """,
    )
    latest_gossip = _safe_one(
        conn,
        """
        SELECT summary, sentiment, reach_count, day
        FROM gossip_items
        ORDER BY day DESC, reach_count DESC, id DESC
        LIMIT 1
        """,
    )
    latest_aid = _safe_one(
        conn,
        """
        SELECT summary, amount_cents, day
        FROM mutual_aid_events
        ORDER BY day DESC, id DESC
        LIMIT 1
        """,
    )

    latest_hardship = _safe_one(
        conn,
        """
        SELECT kind, summary, amount_cents, day
        FROM hardship_events
        ORDER BY day DESC, id DESC
        LIMIT 1
        """,
    )

    hottest_hotspot = None
    try:
        from . import trust_hotspots
        spots = trust_hotspots.feud_hotspots(conn, limit=1)
        if spots and (spots[0]["hardship_linked"] or spots[0]["mutual_feud"]):
            hottest_hotspot = spots[0]
    except Exception:
        pass

    latest_boycott = _safe_one(
        conn,
        """
        SELECT g.name AS group_name, p.name AS place_name, b.started_day, b.until_day
        FROM boycotts b
        JOIN groups g ON g.id = b.group_id
        JOIN places p ON p.id = b.place_id
        ORDER BY b.started_day DESC
        LIMIT 1
        """,
    )

    headlines: list[str] = []
    if hottest_grudge:
        headlines.append(
            f"Tension: {hottest_grudge['a_name']} holds a grudge ({hottest_grudge['grudge']:.0f}) against {hottest_grudge['b_name']}."
        )
    if top_mediator:
        headlines.append(
            f"Peacemaker: {top_mediator['mediator_name']} has brokered {top_mediator['truces_brokered']} truce(s)."
        )
    if top_alliance:
        headlines.append(f"Alliance: {top_alliance['summary']}")
    if latest_gossip:
        headlines.append(f"Word around town: {latest_gossip['summary']}")
    if latest_aid:
        headlines.append(f"Kindness: {latest_aid['summary']}")
    if latest_hardship:
        headlines.append(f"Hardship: {latest_hardship['summary']}")
    if hottest_hotspot:
        tag = "hardship-fueled" if hottest_hotspot["hardship_linked"] else "mutual"
        headlines.append(
            f"Hotspot: {hottest_hotspot['a_name']} vs {hottest_hotspot['b_name']} "
            f"({tag}, heat {hottest_hotspot['heat_score']:.1f})."
        )

    if latest_boycott:
        headlines.append(
            f"Boycott: {latest_boycott['group_name']} is boycotting {latest_boycott['place_name']}."
        )

    top_gossip_buzz = None
    try:
        from . import gossip_pulse
        pulse = gossip_pulse.gossip_reputation_pulse(conn, limit=1)
        if pulse and pulse[0].get("tone") == "embattled" and int(pulse[0].get("total_reach") or 0) >= 3:
            top_gossip_buzz = pulse[0]
            headlines.append(
                f"Buzz: {top_gossip_buzz['name']} is embattled "
                f"({top_gossip_buzz['mentions']} mention(s), reach {top_gossip_buzz['total_reach']})."
            )
    except Exception:
        pass

    top_coalition = None
    try:
        from . import trust_coalitions
        coals = trust_coalitions.shared_rival_coalitions(conn, limit=3)
        if coals:
            top_coalition = next((c for c in coals if c.get("same_clique")), coals[0])
            tag = "clique pile-on" if top_coalition.get("same_clique") else "shared rival"
            headlines.append(
                f"Coalition: {top_coalition['a_name']} and {top_coalition['b_name']} "
                f"both resent {top_coalition['target_name']} "
                f"({tag}, combined grudge {top_coalition['combined_grudge']:.0f})."
            )
    except Exception:
        pass

    morale_alert = None
    try:
        from . import clique_morale
        ms = clique_morale.clique_morale_summary(conn, limit=10)
        low = ms.get("lowest_circle")
        if low and float(low.get("morale_score", 100.0)) < 45.0:
            morale_alert = low
            headlines.append(
                f"Circle Morale: {low['name']} strained at {low['morale_score']}/100 "
                f"(avg grudge {low['avg_grudge']})."
            )
    except Exception:
        pass

    betrayal_risk = None
    try:
        from . import trust_reciprocity
        br = trust_reciprocity.betrayal_risk_summary(conn, limit=5)
        if br["secret_grudge_count"] >= 1 and br["top_risk"]:
            betrayal_risk = br
            top = br["top_risk"]
            headlines.append(
                f"Trust Gap: {top['truster_name']} trusts {top['target_name']} "
                f"(+{top['trust_gap']:.0f} gap) despite a secret grudge."
            )
    except Exception:
        pass

    return {
        "betrayal_risk": betrayal_risk,
        "morale_alert": morale_alert,
        "top_coalition": top_coalition,
        "top_gossip_buzz": top_gossip_buzz,
        "latest_boycott": latest_boycott,
        "hottest_grudge": hottest_grudge,
        "top_mediator": top_mediator,
        "top_alliance": top_alliance,
        "latest_gossip": latest_gossip,
        "latest_aid": latest_aid,
        "latest_hardship": latest_hardship,
        "hottest_hotspot": hottest_hotspot,
        "headlines": headlines,
    }


_STORYLINE_PRIORITY = (
    "Hotspot:",
    "Coalition:",
    "Trust Gap:",
    "Circle Morale:",
    "Boycott:",
    "Buzz:",
    "Hardship:",
    "Tension:",
)


def storylines_digest_line(conn: sqlite3.Connection) -> str | None:
    """Return the single sharpest active relational storyline headline."""
    headlines = relation_storylines(conn)["headlines"]
    if not headlines:
        return None
    for prefix in _STORYLINE_PRIORITY:
        for hl in headlines:
            if hl.startswith(prefix):
                return hl
    return headlines[0]
