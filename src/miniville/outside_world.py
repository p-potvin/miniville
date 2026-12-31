"""Outside-World Interface: Freight Convoys, Regional Market & Migration Pulse (v2.92, v5.37).

Connects Miniville to a deterministic surrounding region without violating
the closed-town money conservation invariant (`total_money_cents` unchanged):

- Reads ``weather_days`` (from ``weather.py``) so storms, blizzards, and
  heatwaves delay or cancel freight convoys and dampen regional tourism.
- Tracks daily regional ``supply_index`` (0.5-1.5), ``visitor_count``,
  ``price_multiplier`` (0.85-1.30), and ``migration_pressure`` (-1.0 to +1.0)
  in indexed SQLite tables (`outside_world_log`).
- Credits or mildly stresses living adult stewards at active commercial/public
  ``places`` via ``trust_ledger.adjust_trust`` when freight arrives cleanly
  vs. suffers storm delays.
- Emits ``NOTABLE`` events on supply disruptions, tourism peaks, and migration
  surges so newspapers, TV, and chronicle digests can pick them up.
"""
from __future__ import annotations

import sqlite3
from typing import Any

from . import trust_ledger
from .events import MINOR, NOTABLE, emit
from .rng import rng_for
from .seasons import season_of
from .timekeeper import TICKS_PER_DAY

FREIGHT_STATUSES = ("arrived", "delayed", "halted")
MAX_STEWARD_UPDATES_PER_DAY = 3
STANDING_CAP = 100


def ensure_outside_world_schema(conn: sqlite3.Connection) -> None:
    """Create ``outside_world_log`` and supporting index if absent."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS outside_world_log (
            day                INTEGER PRIMARY KEY,
            season             TEXT NOT NULL,
            weather_condition  TEXT NOT NULL,
            weather_severity   INTEGER NOT NULL DEFAULT 0,
            freight_status     TEXT NOT NULL,
            freight_cargo      TEXT NOT NULL DEFAULT '',
            supply_index       REAL NOT NULL DEFAULT 1.0,
            price_multiplier   REAL NOT NULL DEFAULT 1.0,
            visitors           INTEGER NOT NULL DEFAULT 0,
            migration_pressure REAL NOT NULL DEFAULT 0.0,
            summary            TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_outside_world_freight "
        "ON outside_world_log(freight_status, day DESC)"
    )


def _read_weather(conn: sqlite3.Connection, day: int) -> tuple[str, int]:
    try:
        row = conn.execute(
            "SELECT condition, severity FROM weather_days WHERE day = ?",
            (day,),
        ).fetchone()
        if row:
            return str(row["condition"]), int(row["severity"])
    except sqlite3.OperationalError:
        pass
    return "clear", 0


def _prev_supply(conn: sqlite3.Connection, day: int) -> float:
    row = conn.execute(
        "SELECT supply_index FROM outside_world_log WHERE day < ? ORDER BY day DESC LIMIT 1",
        (day,),
    ).fetchone()
    return float(row["supply_index"]) if row else 1.0


def _pick_cargo(rng: Any, season: str) -> str:
    by_season = {
        "winter": ("heating fuel & salt", "canned goods & grain", "timber & tools"),
        "spring": ("seedlings & lumber", "hardware & fabric", "dairy & produce"),
        "summer": ("produce & cold goods", "festival supplies", "building materials"),
        "autumn": ("harvest crates & flour", "winter wool & coal", "preserved goods"),
    }
    opts = by_season.get(season, ("dry goods & tools",))
    return str(rng.choice(opts))


def _update_stewards(
    conn: sqlite3.Connection,
    day: int,
    freight_status: str,
) -> int:
    """Nudge trust/reliability/standing for up to 3 living workplace stewards."""
    try:
        rows = conn.execute(
            """
            SELECT a.id, a.name, j.place_id
            FROM jobs j
            JOIN agents a ON a.id = j.agent_id AND a.alive = 1 AND a.is_child = 0
            JOIN places p ON p.id = j.place_id AND p.kind IN ('workplace', 'public')
            ORDER BY COALESCE(a.standing, 0) DESC, a.id ASC
            LIMIT ?
            """,
            (MAX_STEWARD_UPDATES_PER_DAY,),
        ).fetchall()
    except sqlite3.OperationalError:
        return 0

    if not rows:
        return 0

    updated = 0
    for i in range(len(rows)):
        aid = int(rows[i]["id"])
        peer_id = int(rows[(i + 1) % len(rows)]["id"])
        if aid == peer_id:
            continue
        if freight_status == "arrived":
            trust_ledger.adjust_trust(
                conn, peer_id, aid, day=day,
                trust_delta=0.8, reliability_delta=1.0,
                reason="freight_delivered",
            )
            if day % 7 == 0:
                conn.execute(
                    "UPDATE agents SET standing = MIN(?, COALESCE(standing, 0) + 1) WHERE id = ?",
                    (STANDING_CAP, aid),
                )
        elif freight_status == "halted":
            trust_ledger.adjust_trust(
                conn, peer_id, aid, day=day,
                trust_delta=-0.6, reliability_delta=-0.8,
                reason="freight_disrupted",
            )
        else:
            trust_ledger.adjust_trust(
                conn, peer_id, aid, day=day,
                trust_delta=-0.2, reliability_delta=-0.3,
                reason="freight_delayed",
            )
        updated += 1
    return updated


def daily_outside_pulse(
    conn: sqlite3.Connection,
    day: int,
    tick: int | None = None,
    seed: str = "",
) -> dict[str, Any]:
    """Compute and persist one day's outside-world freight, market, and migration pulse."""
    ensure_outside_world_schema(conn)
    day_i = int(day)
    eff_tick = int(tick) if tick is not None else day_i * TICKS_PER_DAY
    season = season_of(day_i)
    condition, severity = _read_weather(conn, day_i)
    prev_supply = _prev_supply(conn, day_i)
    rng = rng_for(seed or "miniville", "outside_world", day_i)

    # Freight arrival depends on weather severity and autonomous shuttle upgrade
    from . import civic_resilience
    shuttle_active = civic_resilience.is_upgrade_active(conn, "autonomous_freight_shuttle")
    roll = rng.random()
    if severity >= 2:
        halt_prob = 0.20 if shuttle_active else 0.55
        freight_status = "halted" if roll < halt_prob else "delayed"
    elif severity == 1:
        freight_status = "delayed" if roll < 0.35 else "arrived"
    else:
        freight_status = "delayed" if roll < 0.08 else "arrived"

    cargo = _pick_cargo(rng, season)

    # Bounded supply index mean-reverts toward 1.0
    if freight_status == "arrived":
        supply_delta = 0.06
    elif freight_status == "delayed":
        supply_delta = -0.05
    else:
        supply_delta = -0.14
    supply_index = round(
        max(0.50, min(1.50, 0.90 * prev_supply + 0.10 * 1.0 + supply_delta)),
        3,
    )
    price_multiplier = round(
        max(0.85, min(1.30, 1.0 + (1.0 - supply_index) * 0.60)),
        3,
    )

    # Regional visitors depend on season + weather
    base_visitors = {"summer": 28, "spring": 18, "autumn": 20, "winter": 10}.get(season, 15)
    weather_mult = {0: 1.0, 1: 0.55, 2: 0.18}.get(severity, 1.0)
    landmarks = 0
    try:
        row = conn.execute("SELECT COUNT(*) AS n FROM civic_projects WHERE status = 'completed'").fetchone()
        if row:
            landmarks = int(row['n'])
    except sqlite3.OperationalError:
        pass
    visitor_bonus = min(12, landmarks * 2)
    visitors = max(0, int(round((base_visitors + visitor_bonus + rng.randint(-4, 8)) * weather_mult)))

    # Population / living conditions pressure for future immigration
    living_pop = int(conn.execute("SELECT COUNT(*) AS n FROM agents WHERE alive = 1").fetchone()["n"])
    pop_factor = max(-0.4, min(0.4, (600 - living_pop) / 1000.0))
    supply_factor = (supply_index - 1.0) * 0.8
    migration_pressure = round(
        max(-1.0, min(1.0, pop_factor + supply_factor + (visitors - 15) * 0.01 + min(0.20, landmarks * 0.04))),
        3,
    )

    if freight_status == "halted":
        summary = (
            f"Regional convoy halted by {condition}; {cargo} undelivered "
            f"(supply {supply_index:.2f}, prices x{price_multiplier:.2f})"
        )
    elif freight_status == "delayed":
        summary = (
            f"Regional convoy carrying {cargo} delayed ({condition}); "
            f"{visitors} visitors in town"
        )
    else:
        summary = (
            f"Regional convoy arrived with {cargo}; "
            f"supply {supply_index:.2f}, {visitors} visitors"
        )

    conn.execute(
        """
        INSERT OR REPLACE INTO outside_world_log(
            day, season, weather_condition, weather_severity,
            freight_status, freight_cargo, supply_index,
            price_multiplier, visitors, migration_pressure, summary
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            day_i,
            season,
            condition,
            severity,
            freight_status,
            cargo,
            supply_index,
            price_multiplier,
            visitors,
            migration_pressure,
            summary,
        ),
    )

    stewards_updated = _update_stewards(conn, day_i, freight_status)

    if freight_status == "halted":
        emit(
            conn, eff_tick, "town_event",
            importance=NOTABLE, text=f"Supply disruption: {summary}.",
            tag="outside_world", freight_status=freight_status,
            supply_index=supply_index, price_multiplier=price_multiplier,
        )
    elif visitors >= 30:
        emit(
            conn, eff_tick, "town_event",
            importance=NOTABLE,
            text=f"Tourism peak: {visitors} regional visitors arrived in Miniville ({cargo}).",
            tag="outside_world", visitors=visitors, season=season,
        )
    elif freight_status == "delayed":
        emit(
            conn, eff_tick, "town_event",
            importance=MINOR, text=f"Freight delayed: {summary}.",
            tag="outside_world", freight_status=freight_status, supply_index=supply_index,
        )

    return {
        "day": day_i,
        "season": season,
        "weather_condition": condition,
        "weather_severity": severity,
        "freight_status": freight_status,
        "freight_cargo": cargo,
        "supply_index": supply_index,
        "price_multiplier": price_multiplier,
        "visitors": visitors,
        "migration_pressure": migration_pressure,
        "stewards_updated": stewards_updated,
        "summary": summary,
    }


def latest_status(conn: sqlite3.Connection) -> dict[str, Any] | None:
    """Return the most recent outside-world snapshot, or None if empty."""
    ensure_outside_world_schema(conn)
    row = conn.execute(
        "SELECT * FROM outside_world_log ORDER BY day DESC LIMIT 1"
    ).fetchone()
    return dict(row) if row else None


def recent_history(conn: sqlite3.Connection, *, limit: int = 14) -> list[dict[str, Any]]:
    """Return recent outside-world daily logs, newest first."""
    ensure_outside_world_schema(conn)
    lim = max(1, min(int(limit), 60))
    rows = conn.execute(
        "SELECT * FROM outside_world_log ORDER BY day DESC LIMIT ?",
        (lim,),
    ).fetchall()
    return [dict(r) for r in rows]


def regional_headline(conn: sqlite3.Connection) -> str | None:
    """Return a concise observer headline summarizing latest freight, prices, and visitors."""
    ow = latest_status(conn)
    if not ow:
        return None
    return (
        f"Regional wire (day {ow['day']}): freight {ow['freight_status']}, "
        f"prices x{float(ow['price_multiplier']):.2f}, "
        f"{int(ow.get('visitors') or 0)} visitor(s)."
    )
