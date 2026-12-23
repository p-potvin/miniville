"""Lakeshore Anglers' Club & Sailboat Regattas (v0.72).

Every 9-14 days, residents gather at ``Lakeshore Marina`` for an angler
fishing derby, sailboat regatta, or (in winter) an ice-fishing gathering.
Severe weather (``storm``, ``blizzard``, ``heatwave``) triggers a
``weather_hold`` with zero dock fees. On clear/mild days, participating
adults pay a strictly conserved 200-cent dock fee (``agent_state ->
town_account``) and the winner receives half the collected pot back
(``town_account -> winner``, 100% conserved).
"""
from __future__ import annotations

import json
import sqlite3
from typing import Any

from . import weather
from .events import MAJOR, NOTABLE, emit
from .rng import rng_for
from .seasons import date_of, season_of
from .timekeeper import TICKS_PER_DAY

MIN_CADENCE_DAYS = 9
MAX_CADENCE_DAYS = 14
P_SCHEDULE_IN_WINDOW = 0.35

DOCK_FEE_CENTS = 200
MIN_FEE_WALLET_CENTS = 2_500
SEVERE_WEATHER = frozenset({"storm", "blizzard", "heatwave"})

FISH_SPECIES: tuple[tuple[str, float, float], ...] = (
    ("Largemouth Bass", 3.2, 11.8),
    ("Rainbow Trout", 2.1, 8.6),
    ("Northern Pike", 6.4, 19.5),
    ("Walleye", 2.8, 10.2),
    ("Yellow Perch", 0.9, 2.4),
)

OUTDOOR_KEYWORDS = frozenset({
    "fishing", "sailing", "boating", "outdoors", "nature",
    "hiking", "swimming", "camping", "sports", "rowing",
})


def ensure_marina_schema(conn: sqlite3.Connection) -> None:
    """Create the `marina_events` table and index if absent."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS marina_events (
            id                 INTEGER PRIMARY KEY AUTOINCREMENT,
            day                INTEGER NOT NULL,
            year               INTEGER NOT NULL,
            season             TEXT NOT NULL,
            kind               TEXT NOT NULL,
            weather_condition  TEXT NOT NULL,
            status             TEXT NOT NULL,
            winner_agent_id    INTEGER REFERENCES agents(id),
            place_id           INTEGER REFERENCES places(id),
            record_label       TEXT NOT NULL DEFAULT '',
            record_value       REAL NOT NULL DEFAULT 0.0,
            dock_fees_cents    INTEGER NOT NULL DEFAULT 0,
            prize_cents        INTEGER NOT NULL DEFAULT 0,
            participants_count INTEGER NOT NULL DEFAULT 0,
            summary            TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_marina_events_day ON marina_events(day DESC)"
    )


def _pick_marina(conn: sqlite3.Connection) -> tuple[int | None, str]:
    for nm in ("Lakeshore Marina", "Riverside Park", "Lush Meadow Park"):
        row = conn.execute(
            "SELECT id, name FROM places WHERE name = ? LIMIT 1", (nm,)
        ).fetchone()
        if row:
            return int(row["id"]), str(row["name"])
    row = conn.execute(
        "SELECT id, name FROM places WHERE district = 'Lakeshore' ORDER BY id ASC LIMIT 1"
    ).fetchone()
    if row:
        return int(row["id"]), str(row["name"])
    return None, "Lakeshore Marina"


def _weather_condition(conn: sqlite3.Connection, day: int, seed: str) -> str:
    try:
        row = conn.execute(
            "SELECT condition FROM weather_days WHERE day = ? LIMIT 1", (day,)
        ).fetchone()
        if row and row["condition"]:
            return str(row["condition"])
    except sqlite3.OperationalError:
        pass
    try:
        info = weather.weather_for(conn, day, seed)
        if isinstance(info, dict) and info.get("condition"):
            return str(info["condition"])
    except Exception:
        pass
    return "clear"


def _pick_participants(conn: sqlite3.Connection, r, count: int) -> list[dict[str, Any]]:
    rows = conn.execute(
        """SELECT a.id, a.name, a.hobbies_json, a.skills_json,
                  COALESCE(s.money_cents, 0) AS money_cents
           FROM agents a
           LEFT JOIN agent_state s ON s.agent_id = a.id
           WHERE a.alive = 1 AND a.is_child = 0
           ORDER BY a.id ASC"""
    ).fetchall()
    if not rows:
        return []
    preferred: list[dict[str, Any]] = []
    general: list[dict[str, Any]] = []
    for row in rows:
        d = {
            "id": int(row["id"]),
            "name": str(row["name"]),
            "money_cents": int(row["money_cents"]),
        }
        tokens: set[str] = set()
        for raw in (row["hobbies_json"], row["skills_json"]):
            try:
                items = json.loads(raw or "[]")
            except (TypeError, ValueError):
                items = []
            if isinstance(items, dict):
                items = list(items.keys()) + list(items.values())
            for it in items:
                tokens.update(w.strip(",.").lower() for w in str(it).split())
        if tokens & OUTDOOR_KEYWORDS:
            preferred.append(d)
        else:
            general.append(d)
    r.shuffle(preferred)
    r.shuffle(general)
    pool = preferred + general
    return pool[: min(count, len(pool))]


def daily_marina(conn: sqlite3.Connection, day: int, seed: str, force: bool = False) -> dict[str, Any]:
    """Potentially host an anglers' derby, sailboat regatta, or ice-fishing event."""
    ensure_marina_schema(conn)
    existing = conn.execute(
        "SELECT id FROM marina_events WHERE day = ? LIMIT 1", (day,)
    ).fetchone()
    if existing and not force:
        return {"held": False, "reason": "already_held"}

    r = rng_for(seed, f"marina:{day}")
    if not force:
        last = conn.execute("SELECT MAX(day) AS d FROM marina_events").fetchone()
        last_day = int(last["d"]) if last and last["d"] is not None else -MAX_CADENCE_DAYS
        gap = day - last_day
        if gap < MIN_CADENCE_DAYS:
            return {"held": False, "reason": "cooldown"}
        if gap < MAX_CADENCE_DAYS and r.random() > P_SCHEDULE_IN_WINDOW:
            return {"held": False, "reason": "skipped"}

    year = date_of(day)[0]
    season = season_of(day)
    cond = _weather_condition(conn, day, seed)
    place_id, place_name = _pick_marina(conn)

    if season == "winter":
        kind = "ice_fishing"
        event_label = "Winter Ice-Fishing Gathering"
    else:
        kind = r.choice(("angler_derby", "sailboat_regatta"))
        event_label = (
            "Lakeshore Anglers' Derby" if kind == "angler_derby" else "Lakeshore Sailboat Regatta"
        )

    if cond in SEVERE_WEATHER:
        summary = f"{event_label} at {place_name} postponed due to {cond} weather."
        conn.execute(
            """INSERT INTO marina_events
               (day, year, season, kind, weather_condition, status, winner_agent_id,
                place_id, record_label, record_value, dock_fees_cents, prize_cents,
                participants_count, summary)
               VALUES (?, ?, ?, ?, ?, 'weather_hold', NULL, ?, '', 0.0, 0, 0, 0, ?)""",
            (day, year, season, kind, cond, place_id, summary),
        )
        emit(
            conn,
            day * TICKS_PER_DAY,
            "marina_event",
            place_id=place_id,
            importance=NOTABLE,
            event_kind=kind,
            status="weather_hold",
            weather=cond,
            summary=summary,
        )
        return {"held": True, "status": "weather_hold", "kind": kind, "summary": summary}

    participants = _pick_participants(conn, r, r.randint(4, 8))
    if not participants:
        return {"held": False, "reason": "no_participants"}

    winner = r.choice(participants)
    dock_fees_cents = 0
    for p in participants:
        if p["money_cents"] >= MIN_FEE_WALLET_CENTS:
            conn.execute(
                "UPDATE agent_state SET money_cents = money_cents - ? WHERE agent_id = ?",
                (DOCK_FEE_CENTS, p["id"]),
            )
            conn.execute(
                "UPDATE town_account SET balance_cents = balance_cents + ? WHERE id = 1",
                (DOCK_FEE_CENTS,),
            )
            dock_fees_cents += DOCK_FEE_CENTS

    prize_cents = dock_fees_cents // 2
    if prize_cents > 0:
        conn.execute(
            "UPDATE town_account SET balance_cents = balance_cents - ? WHERE id = 1",
            (prize_cents,),
        )
        conn.execute(
            "UPDATE agent_state SET money_cents = money_cents + ? WHERE agent_id = ?",
            (prize_cents, winner["id"]),
        )

    for p in participants:
        if p["id"] == winner["id"]:
            conn.execute(
                "UPDATE agent_state SET fun = MIN(100, fun + 8), social = MIN(100, social + 3), "
                "stress = MAX(0, stress - 4) WHERE agent_id = ?",
                (p["id"],),
            )
        else:
            conn.execute(
                "UPDATE agent_state SET fun = MIN(100, fun + 4), social = MIN(100, social + 2), "
                "stress = MAX(0, stress - 2) WHERE agent_id = ?",
                (p["id"],),
            )

    if kind == "sailboat_regatta":
        record_label = "Regatta winning time (min)"
        record_value = round(r.uniform(18.5, 42.0), 1)
        summary = (
            f"{winner['name']} won the {event_label} at {place_name} in "
            f"{record_value} min ({len(participants)} crews, ${prize_cents / 100:.2f} pot)."
        )
    else:
        species, lo, hi = r.choice(FISH_SPECIES)
        record_label = species
        record_value = round(r.uniform(lo, hi), 2)
        summary = (
            f"{winner['name']} won the {event_label} at {place_name} with a "
            f"{record_value} lb {species} (${prize_cents / 100:.2f} pot)."
        )

    conn.execute(
        """INSERT INTO marina_events
           (day, year, season, kind, weather_condition, status, winner_agent_id,
            place_id, record_label, record_value, dock_fees_cents, prize_cents,
            participants_count, summary)
           VALUES (?, ?, ?, ?, ?, 'completed', ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            day, year, season, kind, cond, winner["id"], place_id,
            record_label, record_value, dock_fees_cents, prize_cents,
            len(participants), summary,
        ),
    )

    emit(
        conn,
        day * TICKS_PER_DAY,
        "marina_event",
        place_id=place_id,
        a=winner["id"],
        importance=MAJOR if kind == "sailboat_regatta" else NOTABLE,
        event_kind=kind,
        status="completed",
        record_label=record_label,
        record_value=record_value,
        dock_fees_cents=dock_fees_cents,
        prize_cents=prize_cents,
        summary=summary,
    )

    return {
        "held": True,
        "status": "completed",
        "kind": kind,
        "winner_id": winner["id"],
        "dock_fees_cents": dock_fees_cents,
        "prize_cents": prize_cents,
        "summary": summary,
    }


def list_events(conn: sqlite3.Connection, limit: int = 20) -> list[dict[str, Any]]:
    ensure_marina_schema(conn)
    rows = conn.execute(
        """SELECT m.*, a.name AS winner_name, p.name AS place_name
           FROM marina_events m
           LEFT JOIN agents a ON a.id = m.winner_agent_id
           LEFT JOIN places p ON p.id = m.place_id
           ORDER BY m.day DESC, m.id DESC
           LIMIT ?""",
        (limit,),
    ).fetchall()
    return [dict(r) for r in rows]


def marina_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    ensure_marina_schema(conn)
    stats = conn.execute(
        """SELECT COUNT(*) AS total_events,
                  COALESCE(SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END), 0) AS completed_events,
                  COALESCE(SUM(CASE WHEN status = 'weather_hold' THEN 1 ELSE 0 END), 0) AS weather_holds,
                  COALESCE(SUM(dock_fees_cents), 0) AS total_dock_fees_cents,
                  COALESCE(SUM(prize_cents), 0) AS total_prize_cents
           FROM marina_events"""
    ).fetchone()
    biggest = conn.execute(
        """SELECT m.record_label, m.record_value, m.day, a.name AS winner_name
           FROM marina_events m
           LEFT JOIN agents a ON a.id = m.winner_agent_id
           WHERE m.status = 'completed' AND m.kind != 'sailboat_regatta'
           ORDER BY m.record_value DESC
           LIMIT 1"""
    ).fetchone()
    return {
        "total_events": int(stats["total_events"]) if stats else 0,
        "completed_events": int(stats["completed_events"]) if stats else 0,
        "weather_holds": int(stats["weather_holds"]) if stats else 0,
        "total_dock_fees_cents": int(stats["total_dock_fees_cents"]) if stats else 0,
        "total_prize_cents": int(stats["total_prize_cents"]) if stats else 0,
        "biggest_catch": dict(biggest) if biggest else None,
        "events": list_events(conn, limit=20),
    }
