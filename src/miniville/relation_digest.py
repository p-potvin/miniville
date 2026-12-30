"""Unified Daily Relational Digest (v1.41, v4.62, v5.06).

Zero new tables, bounded read-only aggregator bundling the village's key
relational signals and multi-day trend deltas into one compact object or
human-readable CLI report.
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
    hardship_summary = None
    try:
        from . import hardship_events
        hs = hardship_events.hardship_status(conn, limit=3)
        if hs["total"]:
            hardship_summary = {
                "total": hs["total"],
                "price_squeezes": hs["price_squeezes"],
                "feud_flareups": hs["feud_flareups"],
                "pantry_splits": hs["pantry_splits"],
                "total_shared_cents": hs["total_shared_cents"],
            }
    except Exception:
        pass
    boycotts_active = 0
    try:
        brow = conn.execute("SELECT COUNT(*) AS n FROM boycotts").fetchone()
        boycotts_active = int(brow["n"] or 0) if brow else 0
    except sqlite3.OperationalError:
        pass
    crime_elevated = False
    try:
        from . import crime
        crime_elevated = crime.effective_offend_prob(conn) > crime.P_OFFEND * 1.15
    except Exception:
        pass

    civic_backing = None
    try:
        from . import civic_guarantees
        cg = civic_guarantees.guarantees_summary(conn)
        if cg["loans_rescued"] or cg["peace_bonds_posted"]:
            civic_backing = {
                "loans_rescued": cg["loans_rescued"],
                "peace_bonds_posted": cg["peace_bonds_posted"],
                "total_backed_cents": cg["total_backed_cents"],
            }
    except Exception:
        pass

    trend = None
    try:
        from . import trust_history
        hist = trust_history.history_summary(conn, limit=14)
        if hist["days_recorded"] >= 2:
            latest = hist["series"][-1]
            trend = {
                "days_recorded": hist["days_recorded"],
                "delta_cohesion": hist["delta_cohesion"],
                "latest_gossip_7d": int(latest.get("gossip_items_7d") or 0),
                "latest_boycotts": int(latest.get("active_boycotts") or 0),
            }
    except Exception:
        pass

    morale_alert = None
    try:
        from . import clique_morale
        ms = clique_morale.clique_morale_summary(conn, limit=10)
        low = ms.get("lowest_circle")
        if low and float(low.get("morale_score", 100.0)) < 45.0:
            morale_alert = low
    except Exception:
        pass

    fragile_alert = None
    try:
        from . import trust_fragile
        fs = trust_fragile.fragile_summary(conn, limit=5)
        if fs["loan_default_count"] >= 1 and fs["most_fragile"]:
            fragile_alert = fs
    except Exception:
        pass

    climate = None
    try:
        from . import trust_cohesion
        cs = trust_cohesion.cohesion_status(conn)
        if cs["living_pairs"] > 0:
            climate = {
                "climate": cs["climate"],
                "headline": cs["headline"],
                "cohesion_score": cs["cohesion_score"],
                "grudge_share": cs["grudge_share"],
            }
    except Exception:
        pass

    top_grudge_reason = None
    try:
        from . import trust_reasons
        rs = trust_reasons.reasons_summary(conn, limit=10)
        top_grudge_reason = rs["top_grudge_reason"]
    except Exception:
        pass

    hotspot_alert = None
    try:
        from . import trust_hotspots, trust_mediators
        hs = trust_hotspots.hotspots_summary(conn, limit=5)
        hp = hs.get("hottest_pair")
        if hp:
            med = trust_mediators.mediator_summary(conn, hp["a_id"], hp["b_id"], limit=3)
            hotspot_alert = {
                "a_name": hp["a_name"],
                "b_name": hp["b_name"],
                "heat_score": hp["heat_score"],
                "mutual_feud": hp["mutual_feud"],
                "mutual_feud_count": hs["mutual_feud_count"],
                "best_mediator": med["best_mediator"]["name"] if med["best_mediator"] else None,
            }
    except Exception:
        pass

    return {
        "hotspot_alert": hotspot_alert,
        "climate": climate,
        "top_grudge_reason": top_grudge_reason,
        "fragile_alert": fragile_alert,
        "morale_alert": morale_alert,
        "civic_backing": civic_backing,
        "trend": trend,
        "health": health,
        "top_pillars": pillars,
        "household_solidarity": {
            "count": solidarity["count"],
            "strongest": solidarity["strongest"],
            "most_strained": solidarity["most_strained"],
        },
        "hardship": hardship_summary,
        "boycotts_active": boycotts_active,
        "crime_elevated": crime_elevated,
        "headlines": storylines["headlines"],
    }


def format_relation_digest(digest: dict[str, Any]) -> str:
    """Render the unified relational digest as concise plain text."""
    h = digest["health"]
    lines = [
        f"Cohesion: {h['cohesion_score']}/100 | Avg trust: {h['avg_trust']} | Grudges: {h['grudge_pairs']} ({h['grudge_ratio']:.1%})",
        f"Cliques : {h['clique_count']} ({h['clique_coverage']:.1%} adult coverage) | Polarization: {h['polarization_index']}",
    ]
    cl = digest.get("climate")
    if cl:
        lines.append(f"Climate : {cl['headline']}")
    gr = digest.get("top_grudge_reason")
    if gr:
        lines.append(
            f"Grudge  : top reason '{gr['reason']}' "
            f"(avg {gr['avg_grudge']}, {gr['pair_count']} pair(s))"
        )
    tr = digest.get("trend")
    if tr:
        sign = "+" if tr["delta_cohesion"] >= 0 else ""
        lines.append(
            f"Trend   : {sign}{tr['delta_cohesion']} cohesion over {tr['days_recorded']}d | "
            f"Gossip 7d: {tr['latest_gossip_7d']} | Boycotts: {tr['latest_boycotts']}"
        )
    if digest["top_pillars"]:
        names = ", ".join(f"{p['name']} ({p['social_capital']})" for p in digest["top_pillars"])
        lines.append(f"Pillars : {names}")
    hs = digest["household_solidarity"]
    if hs.get("strongest"):
        lines.append(f"Warmest : {hs['strongest']['household_name']} ({hs['strongest']['solidarity_score']})")
    if hs.get("most_strained"):
        lines.append(f"Strained: {hs['most_strained']['household_name']} ({hs['most_strained']['solidarity_score']})")
    hd = digest.get("hardship")
    if hd:
        lines.append(
            f"Hardship: {hd['price_squeezes']} squeezes, {hd['feud_flareups']} flare-ups, "
            f"{hd['pantry_splits']} pantry splits (${hd['total_shared_cents'] / 100:.2f} shared)"
        )
    bc = int(digest.get("boycotts_active") or 0)
    ce = bool(digest.get("crime_elevated"))
    if bc or ce:
        parts = []
        if bc:
            parts.append(f"{bc} active boycott(s)")
        if ce:
            parts.append("elevated theft risk")
        lines.append(f"Friction: {', '.join(parts)}")
    ha = digest.get("hotspot_alert")
    if ha:
        tag = "mutual feud" if ha.get("mutual_feud") else "one-sided feud"
        med_txt = f", mediator: {ha['best_mediator']}" if ha.get("best_mediator") else ""
        lines.append(
            f"Hotspot : {ha['a_name']} vs {ha['b_name']} "
            f"(heat {ha['heat_score']:.1f}, {tag}{med_txt})"
        )
    fa = digest.get("fragile_alert")
    if fa and fa.get("most_fragile"):
        mf = fa["most_fragile"]
        lines.append(
            f"Fragile : {mf['a_name']} -> {mf['b_name']} "
            f"(gap {mf['fragility_gap']:.0f}, {fa['loan_default_count']} loan default(s))"
        )
    ma = digest.get("morale_alert")
    if ma:
        lines.append(
            f"Morale  : {ma['name']} strained at {ma['morale_score']}/100 "
            f"(avg grudge {ma['avg_grudge']})"
        )
    cb = digest.get("civic_backing")
    if cb:
        lines.append(
            f"Backing : {cb['loans_rescued']} loan(s) rescued, "
            f"{cb['peace_bonds_posted']} peace bond(s) "
            f"(${cb['total_backed_cents'] / 100:.2f} backed)"
        )
    if digest["headlines"]:
        lines.append("Headlines:")
        for hl in digest["headlines"]:
            lines.append(f"  - {hl}")
    return "\n".join(lines)
