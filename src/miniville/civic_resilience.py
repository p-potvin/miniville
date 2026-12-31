"""Cascading Emergency Resilience & Grounded Sci-Fi Modernization (v2.95, v5.36).

Connects existing town systems into a closed resilience & modernization loop:
- Reads ``weather_days`` (severity), ``utility_days`` (brownouts/outages), and
  ``outside_world_log`` (halted freight) to trigger bounded emergency responses.
- Dispatches living volunteers from ``fire_brigade`` (or high-standing adults)
  to protect the affected district: boosting mutual ``trust_scores``, updating
  ``rescues_count``, lifting ``standing``, and trimming resident ``stress``.
- Gradually unlocks 4 realistic near-future civic upgrades funded strictly by
  conserved transfers ``town_account -> builder stewards`` (total money
  remains 100% conserved, purse never drops below ``RESERVE_FLOOR_CENTS``).
- Exposes ``is_upgrade_active(conn, key)`` so ``outside_world.py`` and other
  modules dynamically adapt as the town modernizes.

All SQLite queries are indexed and strictly bounded (O(1) RAM).
"""
from __future__ import annotations

import sqlite3
from typing import Any

from . import economy, trust_ledger
from .events import MAJOR, NOTABLE, emit
from .timekeeper import TICKS_PER_DAY

EMERGENCY_COOLDOWN_DAYS = 7
MAX_RESPONDERS = 3
STANDING_CAP = 100

RESERVE_FLOOR_CENTS = 250_000
UPGRADE_COOLDOWN_DAYS = 10

# Ordered grounded sci-fi modernization track:
# (key, label, min_day, cost_cents, effect_summary)
MODERNIZATION_TRACK: tuple[tuple[str, str, int, int, str], ...] = (
    (
        "municipal_battery_bank",
        "Municipal Battery Bank",
        15,
        60_000,
        "buffers storm brownouts and stabilizes district power",
    ),
    (
        "fiber_mesh_backbone",
        "Fiber & Mesh Backbone",
        35,
        75_000,
        "improves civic coordination and remote steward reliability",
    ),
    (
        "autonomous_freight_shuttle",
        "Autonomous Freight Shuttle",
        60,
        90_000,
        "cuts storm-related outside-world freight halts",
    ),
    (
        "predictive_grid_ai",
        "Predictive Grid AI",
        90,
        110_000,
        "smooths demand peaks and eases outage stress",
    ),
)


def ensure_resilience_schema(conn: sqlite3.Connection) -> None:
    """Create ``resilience_events`` and ``civic_modernization`` tables if absent."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS resilience_events (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            day             INTEGER NOT NULL,
            trigger_kind    TEXT NOT NULL,
            district        TEXT NOT NULL DEFAULT '',
            responders      INTEGER NOT NULL DEFAULT 0,
            battery_buffered INTEGER NOT NULL DEFAULT 0,
            summary         TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_resilience_events_day "
        "ON resilience_events(day DESC)"
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS civic_modernization (
            upgrade_key    TEXT PRIMARY KEY,
            label          TEXT NOT NULL,
            completed_day  INTEGER NOT NULL,
            cost_cents     INTEGER NOT NULL DEFAULT 0,
            stewards_paid  INTEGER NOT NULL DEFAULT 0,
            effect_summary TEXT NOT NULL DEFAULT ''
        )
        """
    )


def is_upgrade_active(conn: sqlite3.Connection, upgrade_key: str) -> bool:
    """Return True if a modernization upgrade has been completed."""
    try:
        row = conn.execute(
            "SELECT 1 FROM civic_modernization WHERE upgrade_key = ? LIMIT 1",
            (str(upgrade_key),),
        ).fetchone()
        return row is not None
    except sqlite3.OperationalError:
        return False


def _recent_emergency(conn: sqlite3.Connection, trigger_kind: str, day: int) -> bool:
    row = conn.execute(
        """
        SELECT 1 FROM resilience_events
        WHERE trigger_kind = ? AND day >= ?
        LIMIT 1
        """,
        (trigger_kind, day - EMERGENCY_COOLDOWN_DAYS),
    ).fetchone()
    return row is not None


def _detect_trigger(conn: sqlite3.Connection, day: int) -> tuple[str, str] | None:
    """Check utility brownout, severe weather, or halted freight for emergency trigger."""
    try:
        util = conn.execute(
            "SELECT grid_status, outage_district FROM utility_days WHERE day = ?",
            (day,),
        ).fetchone()
        if util and str(util["grid_status"]) == "brownout":
            return "grid_brownout", str(util["outage_district"] or "Downtown")
    except sqlite3.OperationalError:
        pass

    try:
        wx = conn.execute(
            "SELECT condition, severity FROM weather_days WHERE day = ?",
            (day,),
        ).fetchone()
        if wx and int(wx["severity"]) >= 2:
            return f"severe_{wx['condition']}", "Lakeshore"
    except sqlite3.OperationalError:
        pass

    try:
        ow = conn.execute(
            "SELECT freight_status FROM outside_world_log WHERE day = ?",
            (day,),
        ).fetchone()
        if ow and str(ow["freight_status"]) == "halted":
            return "freight_halt", "Harbor"
    except sqlite3.OperationalError:
        pass

    try:
        hrow = conn.execute(
            "SELECT COUNT(*) AS n FROM hardship_events "
            "WHERE kind IN ('price_squeeze', 'feud_flareup') AND day > ? AND day <= ?",
            (day - 7, day),
        ).fetchone()
        if hrow and int(hrow["n"] or 0) >= 2:
            return "hardship_spike", "Townwide"
    except sqlite3.OperationalError:
        pass

    return None


def _pick_responders(conn: sqlite3.Connection) -> list[tuple[int, str, bool]]:
    """Select up to ``MAX_RESPONDERS`` living fire brigade volunteers or top-standing adults."""
    selected: list[tuple[int, str, bool]] = []
    try:
        rows = conn.execute(
            """
            SELECT a.id, a.name
            FROM fire_brigade fb
            JOIN agents a ON a.id = fb.agent_id AND a.alive = 1 AND a.is_child = 0
            ORDER BY fb.rescues_count ASC, fb.drills_completed DESC, a.id ASC
            LIMIT ?
            """,
            (MAX_RESPONDERS,),
        ).fetchall()
        for r in rows:
            selected.append((int(r["id"]), str(r["name"]), True))
    except sqlite3.OperationalError:
        pass

    if len(selected) < MAX_RESPONDERS:
        seen = {sid for sid, _, _ in selected}
        rem = MAX_RESPONDERS - len(selected)
        fallback = conn.execute(
            """
            SELECT id, name FROM agents
            WHERE alive = 1 AND is_child = 0
            ORDER BY COALESCE(standing, 0) DESC, id ASC
            LIMIT ?
            """,
            (MAX_RESPONDERS + len(seen),),
        ).fetchall()
        for r in fallback:
            aid = int(r["id"])
            if aid not in seen:
                selected.append((aid, str(r["name"]), False))
                seen.add(aid)
                if len(selected) >= MAX_RESPONDERS:
                    break
        del rem
    return selected


def _run_emergency_response(conn: sqlite3.Connection, day: int, tick: int) -> int:
    trigger = _detect_trigger(conn, day)
    if not trigger:
        return 0
    trigger_kind, district = trigger
    if _recent_emergency(conn, trigger_kind, day):
        return 0

    responders = _pick_responders(conn)
    if not responders:
        return 0

    battery_buffered = 1 if is_upgrade_active(conn, "municipal_battery_bank") else 0
    grid_ai = is_upgrade_active(conn, "predictive_grid_ai")
    stress_relief = 6.0 if (battery_buffered or grid_ai) else 4.0

    for i, (aid, _, is_brigade) in enumerate(responders):
        if is_brigade:
            conn.execute(
                "UPDATE fire_brigade SET rescues_count = rescues_count + 1 WHERE agent_id = ?",
                (aid,),
            )
        conn.execute(
            "UPDATE agents SET standing = MIN(?, COALESCE(standing, 0) + 1) WHERE id = ?",
            (STANDING_CAP, aid),
        )
        conn.execute(
            """
            UPDATE agent_state
            SET stress = MAX(0.0, stress - ?)
            WHERE agent_id = ?
            """,
            (stress_relief, aid),
        )
        peer_id = responders[(i + 1) % len(responders)][0]
        if peer_id != aid:
            trust_ledger.adjust_trust(
                conn, peer_id, aid, day=day,
                trust_delta=2.0, reliability_delta=2.5,
                reason="emergency_response",
            )

    names = ", ".join(nm for _, nm, _ in responders)
    buffer_note = " (battery bank buffered power)" if battery_buffered else ""
    summary = (
        f"Emergency response to {trigger_kind} in {district}: "
        f"{names} mobilized{buffer_note}"
    )
    conn.execute(
        """
        INSERT INTO resilience_events(
            day, trigger_kind, district, responders, battery_buffered, summary
        ) VALUES (?, ?, ?, ?, ?, ?)
        """,
        (day, trigger_kind, district, len(responders), battery_buffered, summary),
    )
    emit(
        conn, tick, "town_event", a=responders[0][0],
        importance=NOTABLE, text=f"Town response: {summary}.",
        tag="resilience", trigger_kind=trigger_kind, district=district,
        battery_buffered=bool(battery_buffered),
        responders=[aid for aid, _, _ in responders],
    )
    return 1


def _maybe_advance_modernization(conn: sqlite3.Connection, day: int, tick: int) -> str | None:
    """Fund the next due modernization upgrade via conserved town_account -> steward stipends."""
    last = conn.execute(
        "SELECT MAX(completed_day) AS d FROM civic_modernization"
    ).fetchone()
    if last and last["d"] is not None and day < int(last["d"]) + UPGRADE_COOLDOWN_DAYS:
        return None

    purse = int(economy.town_balance(conn))
    stewards = _pick_responders(conn)
    if not stewards:
        return None

    for key, label, min_day, cost_cents, effect_summary in MODERNIZATION_TRACK:
        if is_upgrade_active(conn, key):
            continue
        if day < min_day:
            return None
        if purse < RESERVE_FLOOR_CENTS + cost_cents:
            return None

        # Strictly conserved payout: town_account -> steward wallets
        per_steward = cost_cents // len(stewards)
        remainder = cost_cents - per_steward * len(stewards)
        if per_steward <= 0:
            return None

        economy.town_debit(conn, cost_cents)
        for idx, (aid, _, _) in enumerate(stewards):
            amt = per_steward + (remainder if idx == 0 else 0)
            conn.execute(
                "UPDATE agent_state SET money_cents = money_cents + ? WHERE agent_id = ?",
                (amt, aid),
            )
            conn.execute(
                "UPDATE agents SET standing = MIN(?, COALESCE(standing, 0) + 1) WHERE id = ?",
                (STANDING_CAP, aid),
            )

        conn.execute(
            """
            INSERT INTO civic_modernization(
                upgrade_key, label, completed_day, cost_cents, stewards_paid, effect_summary
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (key, label, day, cost_cents, len(stewards), effect_summary),
        )
        emit(
            conn, tick, "town_event", a=stewards[0][0],
            importance=MAJOR,
            text=f"Civic upgrade completed: {label} (${cost_cents / 100:.2f}) — {effect_summary}.",
            tag="modernization", upgrade_key=key, cost_cents=cost_cents,
            stewards=[aid for aid, _, _ in stewards],
        )
        return key

    return None


def daily_resilience_tick(
    conn: sqlite3.Connection,
    day: int,
    tick: int | None = None,
    seed: str = "",
) -> dict[str, Any]:
    """Run emergency resilience coordination and modernization progression."""
    del seed  # deterministic from SQLite state
    ensure_resilience_schema(conn)
    day_i = int(day)
    eff_tick = int(tick) if tick is not None else day_i * TICKS_PER_DAY

    responses = _run_emergency_response(conn, day_i, eff_tick)
    unlocked = _maybe_advance_modernization(conn, day_i, eff_tick)

    return {
        "emergency_responses": responses,
        "upgrade_unlocked": unlocked,
    }


def resilience_status(conn: sqlite3.Connection, *, limit: int = 15) -> dict[str, Any]:
    """Return active modernization upgrades and recent emergency responses."""
    ensure_resilience_schema(conn)
    lim = max(1, min(int(limit), 50))
    upgrades = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM civic_modernization ORDER BY completed_day ASC"
        ).fetchall()
    ]
    events = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM resilience_events ORDER BY day DESC, id DESC LIMIT ?",
            (lim,),
        ).fetchall()
    ]
    hardship_7d = 0
    try:
        latest = conn.execute("SELECT MAX(day) AS d FROM hardship_events").fetchone()
        if latest and latest["d"] is not None:
            cutoff = int(latest["d"]) - 7
            hrow = conn.execute(
                "SELECT COUNT(*) AS n FROM hardship_events WHERE day > ?",
                (cutoff,),
            ).fetchone()
            if hrow:
                hardship_7d = int(hrow["n"] or 0)
    except sqlite3.OperationalError:
        pass
    return {
        "active_upgrades": upgrades,
        "upgrade_count": len(upgrades),
        "total_track_steps": len(MODERNIZATION_TRACK),
        "hardship_events_7d": hardship_7d,
        "recent_emergencies": events,
    }


def resilience_headline(conn: sqlite3.Connection, limit: int = 5) -> str | None:
    """Return a concise observer headline for the latest emergency or civic upgrade."""
    st = resilience_status(conn, limit=limit)
    if st["recent_emergencies"]:
        e = st["recent_emergencies"][0]
        return f"Emergency alert: {e['summary']}."
    if st["active_upgrades"]:
        u = st["active_upgrades"][-1]
        return f"Civic upgrade: {u['label']} online ({u['effect_summary']})."
    return None
