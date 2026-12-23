"""Brass Bandstand & Summer Gazebo Concerts (v0.88).

Every 12-18 days, local musicians host a brass band, jazz quartet, or folk
string concert. Fair weather plays outdoors at Lush Meadow Park gazebo; rain,
storm, snow, or blizzard shifts indoors to Miniville Community Center.
Conserved $3 hat-pass tips transfer strictly ``listener -> bandleader``.
"""
from __future__ import annotations

import json
import sqlite3
from typing import Any

from .events import MAJOR, NOTABLE, emit
from .rng import rng_for
from .seasons import date_of, season_of
from .timekeeper import TICKS_PER_DAY

MIN_CADENCE_DAYS = 12
MAX_CADENCE_DAYS = 18
P_SCHEDULE_IN_WINDOW = 0.35

TIP_CENTS = 300
MIN_TIP_WALLET_CENTS = 2_500
FAIR_WEATHER = frozenset({"clear", "breezy", "overcast"})

ENSEMBLES: tuple[str, ...] = (
    "Old Mill Brass Band",
    "Lakeshore Jazz Quartet",
    "Greenhill Fiddle & Banjo",
    "Downtown Clarinet Trio",
    "Riverbend Acoustic Collective",
)

MUSIC_KEYWORDS = frozenset({
    "music", "guitar", "piano", "singing", "jazz",
    "violin", "drums", "band", "concert", "dancing",
})


def ensure_bandstand_schema(conn: sqlite3.Connection) -> None:
    """Create the `bandstand_concerts` table and index if absent."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS bandstand_concerts (
            id                 INTEGER PRIMARY KEY AUTOINCREMENT,
            day                INTEGER NOT NULL,
            year               INTEGER NOT NULL,
            season             TEXT NOT NULL,
            ensemble           TEXT NOT NULL,
            mode               TEXT NOT NULL,
            weather_condition  TEXT NOT NULL,
            leader_agent_id    INTEGER REFERENCES agents(id),
            place_id           INTEGER REFERENCES places(id),
            audience_count     INTEGER NOT NULL DEFAULT 0,
            tips_cents         INTEGER NOT NULL DEFAULT 0,
            summary            TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_bandstand_concerts_day ON bandstand_concerts(day DESC)"
    )


def _pick_place(conn: sqlite3.Connection, outdoor: bool) -> tuple[int | None, str]:
    names = ("Lush Meadow Park", "Lakeshore Marina") if outdoor else ("Miniville Community Center", "Grand Theater")
    for nm in names:
        row = conn.execute("SELECT id, name FROM places WHERE name = ? LIMIT 1", (nm,)).fetchone()
        if row:
            return int(row["id"]), str(row["name"])
    row = conn.execute("SELECT id, name FROM places WHERE kind IN ('public', 'leisure', 'civic') ORDER BY id ASC LIMIT 1").fetchone()
    return (int(row["id"]), str(row["name"])) if row else (None, "Town Gazebo")


def _weather(conn: sqlite3.Connection, day: int) -> str:
    try:
        row = conn.execute("SELECT condition FROM weather_days WHERE day = ? LIMIT 1", (day,)).fetchone()
        if row and row["condition"]:
            return str(row["condition"])
    except sqlite3.OperationalError:
        pass
    return "clear"


def daily_bandstand(conn: sqlite3.Connection, day: int, seed: str, force: bool = False) -> dict[str, Any]:
    """Potentially host a bandstand concert."""
    ensure_bandstand_schema(conn)
    if conn.execute("SELECT id FROM bandstand_concerts WHERE day = ? LIMIT 1", (day,)).fetchone() and not force:
        return {"held": False, "reason": "already_held"}
    r = rng_for(seed, f"bandstand:{day}")
    if not force:
        last = conn.execute("SELECT MAX(day) AS d FROM bandstand_concerts").fetchone()
        gap = day - (int(last["d"]) if last and last["d"] is not None else -MAX_CADENCE_DAYS)
        if gap < MIN_CADENCE_DAYS:
            return {"held": False, "reason": "cooldown"}
        if gap < MAX_CADENCE_DAYS and r.random() > P_SCHEDULE_IN_WINDOW:
            return {"held": False, "reason": "skipped"}

    rows = conn.execute(
        """SELECT a.id, a.name, a.hobbies_json, a.skills_json,
                  COALESCE(s.money_cents, 0) AS money_cents
           FROM agents a LEFT JOIN agent_state s ON s.agent_id = a.id
           WHERE a.alive = 1 AND a.is_child = 0 ORDER BY a.id ASC"""
    ).fetchall()
    if len(rows) < 2:
        return {"held": False, "reason": "not_enough_people"}
    preferred, everyone = [], []
    for row in rows:
        d = {"id": int(row["id"]), "name": str(row["name"]), "money_cents": int(row["money_cents"])}
        everyone.append(d)
        tokens: set[str] = set()
        for raw in (row["hobbies_json"], row["skills_json"]):
            try:
                items = json.loads(raw or "[]")
            except (TypeError, ValueError):
                items = []
            for it in (items if isinstance(items, list) else []):
                tokens.update(w.strip(",.").lower() for w in str(it).split())
        if tokens & MUSIC_KEYWORDS:
            preferred.append(d)
    leader = r.choice(preferred if preferred else everyone)
    listeners = [x for x in everyone if x["id"] != leader["id"]]
    r.shuffle(listeners)
    listeners = listeners[: r.randint(min(2, len(listeners)), min(8, len(listeners)))]

    year, season = date_of(day)[0], season_of(day)
    cond = _weather(conn, day)
    outdoor = season in ("spring", "summer", "autumn") and cond in FAIR_WEATHER
    mode = "outdoor_gazebo" if outdoor else "indoor_hall"
    ensemble = r.choice(ENSEMBLES)
    place_id, place_name = _pick_place(conn, outdoor)

    tips_cents = 0
    for ls in listeners:
        conn.execute(
            "UPDATE agent_state SET fun = MIN(100, fun + 6), social = MIN(100, social + 4), "
            "stress = MAX(0, stress - 3) WHERE agent_id = ?", (ls["id"],),
        )
        if ls["money_cents"] >= MIN_TIP_WALLET_CENTS and r.random() < 0.65:
            conn.execute("UPDATE agent_state SET money_cents = money_cents - ? WHERE agent_id = ?", (TIP_CENTS, ls["id"]))
            conn.execute("UPDATE agent_state SET money_cents = money_cents + ? WHERE agent_id = ?", (TIP_CENTS, leader["id"]))
            tips_cents += TIP_CENTS
    conn.execute("UPDATE agent_state SET fun = MIN(100, fun + 6), stress = MAX(0, stress - 2) WHERE agent_id = ?", (leader["id"],))

    audience_count = len(listeners) + 1
    summary = (
        f"{leader['name']} led {ensemble} ({mode.replace('_', ' ')}) at {place_name} "
        f"for {audience_count} listeners (${tips_cents / 100:.2f} hat-pass tips)."
    )
    conn.execute(
        """INSERT INTO bandstand_concerts
           (day, year, season, ensemble, mode, weather_condition, leader_agent_id,
            place_id, audience_count, tips_cents, summary)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (day, year, season, ensemble, mode, cond, leader["id"], place_id, audience_count, tips_cents, summary),
    )
    emit(
        conn, day * TICKS_PER_DAY, "bandstand_concert",
        place_id=place_id, a=leader["id"],
        importance=MAJOR if audience_count >= 7 else NOTABLE,
        ensemble=ensemble, mode=mode, audience_count=audience_count, tips_cents=tips_cents, summary=summary,
    )
    return {"held": True, "ensemble": ensemble, "mode": mode, "audience_count": audience_count, "tips_cents": tips_cents, "summary": summary}


def list_concerts(conn: sqlite3.Connection, limit: int = 20) -> list[dict[str, Any]]:
    ensure_bandstand_schema(conn)
    rows = conn.execute(
        """SELECT b.*, a.name AS leader_name, p.name AS place_name
           FROM bandstand_concerts b
           LEFT JOIN agents a ON a.id = b.leader_agent_id
           LEFT JOIN places p ON p.id = b.place_id
           ORDER BY b.day DESC, b.id DESC LIMIT ?""",
        (limit,),
    ).fetchall()
    return [dict(r) for r in rows]


def bandstand_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    ensure_bandstand_schema(conn)
    stats = conn.execute(
        """SELECT COUNT(*) AS total_concerts,
                  COALESCE(SUM(CASE WHEN mode = 'outdoor_gazebo' THEN 1 ELSE 0 END), 0) AS outdoor_count,
                  COALESCE(SUM(audience_count), 0) AS total_audience,
                  COALESCE(SUM(tips_cents), 0) AS total_tips_cents
           FROM bandstand_concerts"""
    ).fetchone()
    return {
        "total_concerts": int(stats["total_concerts"]) if stats else 0,
        "outdoor_count": int(stats["outdoor_count"]) if stats else 0,
        "total_audience": int(stats["total_audience"]) if stats else 0,
        "total_tips_cents": int(stats["total_tips_cents"]) if stats else 0,
        "concerts": list_concerts(conn, limit=20),
    }
