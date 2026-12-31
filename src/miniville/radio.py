"""Town Radio (WMNV 94.3 FM) & Oral History Broadcasts (v0.32).

Every small town has a community radio voice that ties neighborhoods together:

* **WMNV 94.3 FM (`radio_broadcasts` table)** — broadcast from the studio at
  `Miniville Community Center` (or `Miniville Gazette`), hosted by local
  journalists, musicians, and gregarious residents.
* **Program Rotation (`air_broadcast`)** — every two days, WMNV airs one of
  three signature programs:
  1. `oral_history` (*Voices of Miniville*) — interviews an elder (age 60+) or
     high-standing pillar about their signature knack, family tradition, or
     hometown roots, warming host–guest bonds and awarding +1 standing.
  2. `live_music` (*Front-Porch Sessions*) — features a musical resident playing
     live on-air, lifting town-wide morale (+2 fun, -1 stress for listeners).
  3. `main_street_spotlight` (*Main Street Almanac*) — spotlights an open local
     business and its staff, boosting morale.
"""
from __future__ import annotations

import sqlite3
from typing import Any

from .events import MINOR, NOTABLE, emit
from .individual import profile_of
from .memory import remember
from .rng import rng_for
from .seasons import season_of
from .timekeeper import day_of
from . import trust_ledger


def air_broadcast(conn: sqlite3.Connection, tick: int,
                  seed: str = "miniville") -> dict[str, Any] | None:
    """Air a WMNV 94.3 FM community radio program."""
    day = day_of(tick)
    if day % 2 != 1:
        return None

    already = conn.execute(
        "SELECT 1 FROM radio_broadcasts WHERE day = ? LIMIT 1", (day,)
    ).fetchone()
    if already:
        return None

    r = rng_for(seed, "wmnv_radio", day)
    studio = conn.execute(
        """SELECT id, name FROM places
           WHERE name IN ('Miniville Community Center', 'Miniville Gazette')
           ORDER BY id ASC LIMIT 1"""
    ).fetchone()
    studio_id = int(studio["id"]) if studio else None

    hosts = conn.execute(
        """SELECT id, name, occupation FROM agents
           WHERE alive = 1 AND is_child = 0
           ORDER BY COALESCE(standing, 0) DESC, id ASC LIMIT 35"""
    ).fetchall()
    if not hosts:
        return None

    host = r.choice(hosts)
    hid = int(host["id"])
    season = season_of(day)

    show_kind = r.choice(("oral_history", "live_music", "main_street_spotlight"))
    guest_id = None
    guest_name = None

    if show_kind == "oral_history":
        elders = conn.execute(
            """SELECT a.id, a.name, a.age, a.occupation, h.tradition
               FROM agents a
               LEFT JOIN households h ON h.id = a.household_id
               WHERE a.alive = 1 AND a.is_child = 0 AND a.id != ?
                 AND (a.age >= 55 OR COALESCE(a.standing, 0) >= 8)
               ORDER BY a.age DESC, COALESCE(a.standing, 0) DESC, a.id ASC
               LIMIT 25""",
            (hid,),
        ).fetchall()
        if elders:
            g = r.choice(elders)
            guest_id = int(g["id"])
            guest_name = g["name"]
            prof = profile_of(conn, guest_id, seed)
            knack = prof.get("knack", "their craft")
            trad = g["tradition"] or "Sunday porch gatherings"
            title = f"Voices of Miniville: {guest_name} on {knack.title()}"
            transcript = (
                f"On WMNV 94.3 FM, host {host['name']} interviewed {guest_name} "
                f"(age {g['age']}) about a lifetime of {knack} and keeping up "
                f"{trad} through the {season} months."
            )
            conn.execute(
                "UPDATE agents SET standing = COALESCE(standing, 0) + 1 WHERE id = ?",
                (guest_id,),
            )
        else:
            show_kind = "main_street_spotlight"

    if show_kind == "live_music":
        musicians = conn.execute(
            """SELECT id, name, hobbies_json, skills_json FROM agents
               WHERE alive = 1 AND is_child = 0 AND id != ?
                 AND (hobbies_json LIKE '%music%' OR hobbies_json LIKE '%guitar%'
                      OR hobbies_json LIKE '%sing%' OR skills_json LIKE '%music%')
               ORDER BY id ASC LIMIT 25""",
            (hid,),
        ).fetchall()
        if not musicians:
            musicians = [h for h in hosts if int(h["id"]) != hid]
        if musicians:
            g = r.choice(musicians)
            guest_id = int(g["id"])
            guest_name = g["name"]
            title = f"WMNV Front-Porch Acoustic Session with {guest_name}"
            transcript = (
                f"{guest_name} joined {host['name']} in the WMNV 94.3 FM studio "
                f"for an acoustic {season} evening set that had radios glowing across town."
            )
            listeners = conn.execute(
                "SELECT id FROM agents WHERE alive = 1 ORDER BY id LIMIT 40"
            ).fetchall()
            lids = [int(x["id"]) for x in listeners]
            if lids:
                ph = ",".join("?" * len(lids))
                conn.execute(
                    f"""UPDATE agent_state
                        SET fun = MIN(100, fun + 2), stress = MAX(0, stress - 1)
                        WHERE agent_id IN ({ph})""",
                    lids,
                )
        else:
            show_kind = "main_street_spotlight"

    if show_kind == "main_street_spotlight":
        biz = conn.execute(
            """SELECT p.id, p.name, p.district FROM businesses b
               JOIN places p ON p.id = b.place_id
               WHERE b.status = 'open'
               ORDER BY b.traffic_today DESC, p.id ASC LIMIT 12"""
        ).fetchall()
        vname = r.choice(biz)["name"] if biz else "Main Street"
        title = f"Main Street Almanac: {vname} Spotlight"
        transcript = (
            f"Host {host['name']} signed on WMNV 94.3 FM with the {season} "
            f"weather almanac and a spotlight on the crew at {vname}."
        )

    conn.execute(
        """INSERT INTO radio_broadcasts(
               day, tick, host_id, guest_id, show_kind, title, transcript)
           VALUES(?, ?, ?, ?, ?, ?, ?)""",
        (day, tick, hid, guest_id, show_kind, title, transcript),
    )

    if guest_id:
        lo, hi = min(hid, guest_id), max(hid, guest_id)
        conn.execute(
            """INSERT INTO relationships(a_id,b_id,familiarity,affinity,romance,
                   label,interactions,last_met_tick)
               VALUES(?,?,6.0,7.0,0.0,'acquaintance',1,?)
               ON CONFLICT(a_id,b_id) DO UPDATE SET
                 familiarity = MIN(100.0, relationships.familiarity + 3.5),
                 affinity = MIN(100.0, relationships.affinity + 4.5),
                 interactions = relationships.interactions + 1,
                 last_met_tick = excluded.last_met_tick""",
            (lo, hi, tick),
        )
        for x, y in ((hid, guest_id), (guest_id, hid)):
            trust_ledger.adjust_trust(
                conn, x, y, day=day_of(tick),
                trust_delta=2.0, reliability_delta=1.0, reason="radio_interview",
            )
        remember(conn, guest_id, tick,
                 f"I was interviewed by {host['name']} on WMNV 94.3 FM ({title})!",
                 kind="personal", importance=4)

    remember(conn, hid, tick,
             f"Hosted '{title}' on WMNV 94.3 FM community radio.",
             kind="personal", importance=3)
    emit(conn, tick, "life_event", place_id=studio_id, a=hid, b=guest_id,
         importance=NOTABLE if show_kind == "oral_history" else MINOR,
         text=f"hosted '{title}' on WMNV 94.3 FM",
         tag="radio_broadcast", show_kind=show_kind, title=title)
    return {"day": day, "show_kind": show_kind, "title": title}


def due(conn: sqlite3.Connection, tick: int,
        seed: str = "miniville") -> dict[str, int]:
    res = air_broadcast(conn, tick, seed)
    return {"broadcasts": 1 if res else 0}


def list_broadcasts(conn: sqlite3.Connection, limit: int = 25) -> list[dict[str, Any]]:
    rows = conn.execute(
        """SELECT r.*, ha.name AS host_name, ga.name AS guest_name
           FROM radio_broadcasts r
           LEFT JOIN agents ha ON ha.id = r.host_id
           LEFT JOIN agents ga ON ga.id = r.guest_id
           ORDER BY r.id DESC LIMIT ?""",
        (limit,),
    ).fetchall()
    return [dict(x) for x in rows]


def radio_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    total = conn.execute("SELECT COUNT(*) n FROM radio_broadcasts").fetchone()["n"]
    oral = conn.execute(
        "SELECT COUNT(*) n FROM radio_broadcasts WHERE show_kind = 'oral_history'"
    ).fetchone()["n"]
    music = conn.execute(
        "SELECT COUNT(*) n FROM radio_broadcasts WHERE show_kind = 'live_music'"
    ).fetchone()["n"]
    return {
        "total_broadcasts": int(total),
        "oral_histories": int(oral),
        "live_music_sessions": int(music),
        "recent": list_broadcasts(conn, limit=15),
    }


def build_radio_civic_bulletin(conn: sqlite3.Connection) -> dict[str, Any]:
    """Return a concise WMNV 94.3 FM on-air civic & regional bulletin (bounded, O(1) RAM)."""
    from . import civic_resilience, outside_world
    lines: list[str] = []
    import sqlite3 as _sq
    try:
        urow = conn.execute(
            "SELECT grid_status FROM utility_days ORDER BY day DESC LIMIT 1"
        ).fetchone()
        g_status = str(urow["grid_status"]) if urow and urow["grid_status"] else "normal"
    except _sq.OperationalError:
        g_status = "normal"
    try:
        wrow = conn.execute(
            "SELECT condition, severity FROM weather_days ORDER BY day DESC LIMIT 1"
        ).fetchone()
        w_cond = str(wrow["condition"]) if wrow and wrow["condition"] else "clear"
        w_sev = int(wrow["severity"]) if wrow and wrow["severity"] is not None else 0
    except _sq.OperationalError:
        w_cond, w_sev = "clear", 0
    if g_status == "brownout" or w_sev >= 2:
        parts = []
        if g_status == "brownout":
            parts.append("power brownout (reduced police visibility)")
        if w_sev >= 2:
            parts.append(f"severe {w_cond} (severity {w_sev})")
        lines.append(f"Crisis Advisory: {', '.join(parts)}.")

    ow = outside_world.latest_status(conn)
    if ow:
        lines.append(f"Regional Wire: {ow['summary']}.")
    res = civic_resilience.resilience_status(conn, limit=1)
    if res["active_upgrades"]:
        u = res["active_upgrades"][-1]
        lines.append(f"Grid & Tech Update: {u['label']} online ({u['effect_summary']}).")
    if res["recent_emergencies"]:
        e = res["recent_emergencies"][0]
        lines.append(f"Emergency Alert: {e['summary']}.")
    try:
        from . import hardship_events
        hs = hardship_events.hardship_status(conn, limit=1)
        if hs["recent"]:
            lines.append(f"Hardship Watch: {hs['recent'][0]['summary']}.")
    except Exception:
        pass
    try:
        from . import trust_fragile
        fs = trust_fragile.fragile_summary(conn, limit=5)
        if fs["loan_default_count"] >= 1 and fs["most_fragile"]:
            mf = fs["most_fragile"]
            lines.append(
                f"Fragile Tie: {mf['a_name']} -> {mf['b_name']} "
                f"(gap {mf['fragility_gap']:.0f}, {fs['loan_default_count']} loan default(s))."
            )
    except Exception:
        pass
    try:
        from . import trust_reciprocity
        br = trust_reciprocity.betrayal_risk_summary(conn, limit=5)
        if br["secret_grudge_count"] >= 1 and br["top_risk"]:
            top = br["top_risk"]
            lines.append(
                f"Trust Gap: {top['truster_name']} trusts {top['target_name']} "
                f"(+{top['trust_gap']:.0f} gap) despite a secret grudge."
            )
    except Exception:
        pass
    try:
        from . import trust_polarity
        phl = trust_polarity.polarity_headline(conn, limit=5)
        if phl:
            lines.append(f"Polarizing: {phl}")
    except Exception:
        pass
    try:
        from . import clique_morale
        circles = clique_morale.clique_morale_snapshot(conn, limit=10)
        if circles:
            lowest = min(circles, key=lambda c: c["morale_score"])
            if float(lowest["morale_score"]) < 55.0:
                lines.append(
                    f"Circle Morale Alert: {lowest['name']} at {lowest['morale_score']}/100 "
                    f"(stress {lowest['avg_stress']})."
                )
    except Exception:
        pass
    try:
        brow = conn.execute(
            """SELECT g.name AS group_name, p.name AS place_name
               FROM boycotts b
               JOIN groups g ON g.id = b.group_id
               JOIN places p ON p.id = b.place_id
               ORDER BY b.started_day DESC LIMIT 1"""
        ).fetchone()
        if brow:
            lines.append(
                f"Boycott Watch: {brow['group_name']} is boycotting {brow['place_name']}."
            )
    except Exception:
        pass
    try:
        from . import gossip_pulse
        pulse = gossip_pulse.gossip_reputation_pulse(conn, limit=1)
        if pulse:
            top = pulse[0]
            lines.append(
                f"Gossip Buzz: {top['name']} is {top['tone']} "
                f"({top['mentions']} mention(s), reach {top['total_reach']})."
            )
    except Exception:
        pass
    try:
        cg = conn.execute(
            """SELECT kind, summary FROM civic_guarantees
               WHERE kind IN ('loan_cosign', 'peace_bond')
               ORDER BY day DESC, id DESC LIMIT 1"""
        ).fetchone()
        if cg and cg["summary"]:
            lines.append(f"Civic Backing: {cg['summary']}.")
    except Exception:
        pass
    try:
        from . import trust_coalitions
        coals = trust_coalitions.shared_rival_coalitions(conn, limit=3)
        if coals:
            top_c = next((c for c in coals if c.get("same_clique")), coals[0])
            tag = "clique pile-on" if top_c.get("same_clique") else "shared rival"
            lines.append(
                f"Coalition Watch: {top_c['a_name']} and {top_c['b_name']} "
                f"both resent {top_c['target_name']} ({tag}, grudge {top_c['combined_grudge']:.0f})."
            )
    except Exception:
        pass
    try:
        from . import clique_morale
        ms = clique_morale.clique_morale_summary(conn, limit=10)
        low = ms.get("lowest_circle")
        if low and float(low.get("morale_score", 100.0)) < 45.0:
            lines.append(
                f"Circle Morale: {low['name']} strained at {low['morale_score']}/100 "
                f"(avg grudge {low['avg_grudge']})."
            )
    except Exception:
        pass
    try:
        from . import clique_rivalry
        riv_hl = clique_rivalry.rivalry_headline(conn, limit=3)
        if riv_hl:
            lines.append(riv_hl)
    except Exception:
        pass
    try:
        from . import social_influence
        pillar_hl = social_influence.social_pillars_headline(conn, limit=3)
        if pillar_hl:
            lines.append(pillar_hl)
    except Exception:
        pass
    try:
        from . import trust_history
        hist = trust_history.history_summary(conn, limit=14)
        if hist["days_recorded"] >= 2:
            latest = hist["series"][-1]
            delta = hist["delta_cohesion"]
            sign = "+" if delta >= 0 else ""
            lines.append(
                f"Trust Trend: cohesion {sign}{delta} over {hist['days_recorded']}d "
                f"({int(latest.get('gossip_items_7d') or 0)} gossip 7d, "
                f"{int(latest.get('active_boycotts') or 0)} boycott(s))."
            )
    except Exception:
        pass
    return {
        "station": "WMNV 94.3 FM",
        "bulletins": lines,
        "count": len(lines),
    }
