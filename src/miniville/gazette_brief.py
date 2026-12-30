"""Bounded Weekly Civic, Resilience & Regional Press Digest (v3.08).

Pulls together live summaries from four interconnected modules into one
observer-friendly briefing for the API, CLI, and Gazette:
- ``outside_world`` (latest freight, supply, prices, visitors, migration)
- ``civic_guarantees`` (loans rescued, peace bonds, fragile-tie strain)
- ``civic_resilience`` (completed upgrades, recent emergency responses)
- ``civic_reputation`` (top civic leaders for town council context)

All queries are SQLite-indexed and strictly bounded (O(1) RAM).
"""
from __future__ import annotations

import sqlite3
from typing import Any

from . import civic_guarantees, civic_reputation, civic_resilience, outside_world


def build_civic_brief(conn: sqlite3.Connection, *, limit: int = 5) -> dict[str, Any]:
    """Build a bounded cross-system briefing for press, API, and CLI consumers."""
    lim = max(1, min(int(limit), 20))
    ow_latest = outside_world.latest_status(conn)
    ow_hist = outside_world.recent_history(conn, limit=min(lim, 7))
    guarantees = civic_guarantees.guarantees_summary(conn)
    resilience = civic_resilience.resilience_status(conn, limit=lim)
    leaders = civic_reputation.candidate_civic_cards(conn, limit=lim)

    headlines: list[str] = []
    if resilience["active_upgrades"]:
        latest_up = resilience["active_upgrades"][-1]
        headlines.append(
            f"Modernization: {latest_up['label']} active since Day {latest_up['completed_day']}."
        )
    if ow_latest:
        headlines.append(
            f"Regional Desk: {ow_latest['summary']}."
        )
    if guarantees["loans_rescued"] or guarantees["peace_bonds_posted"]:
        headlines.append(
            f"Civic Solidarity: {guarantees['loans_rescued']} loans rescued and "
            f"{guarantees['peace_bonds_posted']} peace bonds posted "
            f"(${guarantees['total_backed_cents'] / 100:.2f} backed)."
        )
    if resilience["recent_emergencies"]:
        em = resilience["recent_emergencies"][0]
        headlines.append(f"Emergency Desk: {em['summary']}.")

    landmarks_completed = 0
    try:
        row = conn.execute("SELECT COUNT(*) AS n FROM civic_projects WHERE status = 'completed'").fetchone()
        if row:
            landmarks_completed = int(row["n"])
    except sqlite3.OperationalError:
        pass

    top_household = None
    try:
        from . import household_solidarity
        hh = household_solidarity.household_solidarity_ranking(conn, limit=1)
        if hh:
            top_household = hh[0]
    except Exception:
        pass

    morale_alert = None
    try:
        from . import clique_morale
        circles = clique_morale.clique_morale_snapshot(conn, limit=10)
        if circles:
            lowest = min(circles, key=lambda c: c["morale_score"])
            if float(lowest["morale_score"]) < 55.0:
                morale_alert = lowest
                headlines.append(
                    f"Circle Morale: {lowest['name']} strained at {lowest['morale_score']}/100 "
                    f"(stress {lowest['avg_stress']}, gossip {lowest['gossip_net']:+d})."
                )
    except Exception:
        pass

    hardship_pulse = None
    try:
        from . import hardship_events
        hp = hardship_events.hardship_status(conn, limit=3)
        if hp["total"]:
            hardship_pulse = {
                "total": hp["total"],
                "price_squeezes": hp["price_squeezes"],
                "feud_flareups": hp["feud_flareups"],
                "pantry_splits": hp["pantry_splits"],
                "total_shared_cents": hp["total_shared_cents"],
                "latest": hp["recent"][0] if hp["recent"] else None,
            }
            if hp["recent"]:
                headlines.append(f"Hardship Desk: {hp['recent'][0]['summary']}.")
    except Exception:
        pass

    gossip_buzz = None
    try:
        from . import gossip_pulse
        pulse = gossip_pulse.gossip_reputation_pulse(conn, limit=1)
        if pulse:
            gossip_buzz = pulse[0]
    except Exception:
        pass

    g_status = "normal"
    try:
        urow = conn.execute(
            "SELECT grid_status FROM utility_days ORDER BY day DESC LIMIT 1"
        ).fetchone()
        if urow and urow["grid_status"]:
            g_status = str(urow["grid_status"])
    except sqlite3.OperationalError:
        pass
    w_cond, w_sev = "clear", 0
    try:
        wrow = conn.execute(
            "SELECT condition, severity FROM weather_days ORDER BY day DESC LIMIT 1"
        ).fetchone()
        if wrow:
            w_cond = str(wrow["condition"] or "clear")
            w_sev = int(wrow["severity"] or 0)
    except sqlite3.OperationalError:
        pass
    crisis_active = (g_status == "brownout") or (w_sev >= 2)
    crisis_pulse = {
        "grid_status": g_status,
        "weather_condition": w_cond,
        "weather_severity": w_sev,
        "active": crisis_active,
    }
    if crisis_active:
        parts = []
        if g_status == "brownout":
            parts.append("brownout active")
        if w_sev >= 2:
            parts.append(f"severe {w_cond} (severity {w_sev})")
        headlines.insert(0, f"Crisis Desk: {', '.join(parts)}.")

    boycotts_active = 0
    try:
        brow = conn.execute("SELECT COUNT(*) AS n FROM boycotts").fetchone()
        boycotts_active = int(brow["n"] or 0) if brow else 0
    except sqlite3.OperationalError:
        pass
    if boycotts_active:
        headlines.append(f"Civic Friction: {boycotts_active} venue boycott(s) currently active.")

    top_coalition = None
    try:
        from . import trust_coalitions
        coals = trust_coalitions.shared_rival_coalitions(conn, limit=3)
        if coals:
            top_coalition = next((c for c in coals if c.get("same_clique")), coals[0])
            tag = "clique pile-on" if top_coalition.get("same_clique") else "shared rival"
            headlines.append(
                f"Coalition Desk: {top_coalition['a_name']} and {top_coalition['b_name']} "
                f"both resent {top_coalition['target_name']} "
                f"({tag}, combined grudge {top_coalition['combined_grudge']:.0f})."
            )
    except Exception:
        pass

    trust_trend = None
    try:
        from . import trust_history
        hist = trust_history.history_summary(conn, limit=14)
        if hist["days_recorded"] >= 2:
            latest = hist["series"][-1]
            delta = hist["delta_cohesion"]
            sign = "+" if delta >= 0 else ""
            trust_trend = {
                "days_recorded": hist["days_recorded"],
                "delta_cohesion": delta,
                "latest_gossip_7d": int(latest.get("gossip_items_7d") or 0),
                "latest_boycotts": int(latest.get("active_boycotts") or 0),
            }
            headlines.append(
                f"Trend Desk: cohesion {sign}{delta} over {hist['days_recorded']}d "
                f"({trust_trend['latest_gossip_7d']} gossip 7d, "
                f"{trust_trend['latest_boycotts']} boycott(s))."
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
                f"(+{top['trust_gap']:.0f} gap) despite a secret grudge "
                f"({br['secret_grudge_count']} pair(s) at risk)."
            )
    except Exception:
        pass

    return {
        "betrayal_risk": betrayal_risk,
        "trust_trend": trust_trend,
        "top_coalition": top_coalition,
        "boycotts_active": boycotts_active,
        "crisis_pulse": crisis_pulse,
        "morale_alert": morale_alert,
        "hardship_pulse": hardship_pulse,
        "gossip_buzz": gossip_buzz,
        "top_household": top_household,
        "landmarks_completed": landmarks_completed,
        "headlines": headlines,
        "regional_latest": ow_latest,
        "regional_days": len(ow_hist),
        "guarantees": guarantees,
        "resilience": {
            "upgrade_count": resilience["upgrade_count"],
            "total_track_steps": resilience["total_track_steps"],
            "active_upgrades": resilience["active_upgrades"],
            "recent_emergencies": resilience["recent_emergencies"],
        },
        "top_civic_leaders": leaders,
    }
