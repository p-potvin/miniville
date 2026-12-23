"""Seasonal Pond Skate & Roller Social (v0.92).

Every 11-17 days, neighbors gather for an open skate night. In winter or when
temperatures dip to freezing (<= 34 F), skaters lace up outdoors on the frozen
pond at Lakeshore Marina or Lush Meadow Park; milder weather moves indoors to
a roller & music social at Miniville Community Center. Conserved $4 hot-cocoa
and skate-rental tips transfer strictly ``skater -> host``.
"""
from __future__ import annotations

import json
import sqlite3
from typing import Any

from .events import MAJOR, NOTABLE, emit
from .rng import rng_for
from .seasons import date_of, season_of
from .timekeeper import TICKS_PER_DAY

MIN_CADENCE_DAYS = 11
MAX_CADENCE_DAYS = 17
P_SCHEDULE_IN_WINDOW = 0.36

TIP_CENTS = 400
MIN_TIP_WALLET_CENTS = 2_500
ICE_WEATHER = frozenset({"clear", "breezy", "overcast", "snow"})

THEMES: tuple[str, ...] = (
    "Lantern & Cocoa Skate",
    "Classic Vinyl Roll",
    "Twilight Figure-Eight",
    "Family Skate & Warm Cider",
    "Weekend Rink Social",
)

SKATE_KEYWORDS = frozenset({
    "skating", "hockey", "dancing", "roller", "music",
    "fitness", "winter", "sports", "outdoors", "social",
})


def ensure_ice_rink_schema(conn: sqlite3.Connection) -> None:
    """Create the `skate_sessions` table and index if absent."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS skate_sessions (
            id                INTEGER PRIMARY KEY AUTOINCREMENT,
            day               INTEGER NOT NULL,
            year              INTEGER NOT NULL,
            season            TEXT NOT NULL,
            theme             TEXT NOT NULL,
            mode              TEXT NOT NULL,
            weather_condition TEXT NOT NULL,
            host_agent_id     INTEGER REFERENCES agents(id),
            place_id          INTEGER REFERENCES places(id),
            skater_count      INTEGER NOT NULL DEFAULT 0,
            tips_cents        INTEGER NOT NULL DEFAULT 0,
            summary           TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_skate_sessions_day ON skate_sessions(day DESC)"
    )


def _pick_place(conn: sqlite3.Connection, outdoor_ice: bool) -> tuple[int | None, str]:
    names = ("Lakeshore Marina", "Lush Meadow Park") if outdoor_ice else ("Miniville Community Center", "Grand Theater")
    for nm in names:
        row = conn.execute("SELECT id, name FROM places WHERE name = ? LIMIT 1", (nm,)).fetchone()
        if row:
            return int(row["id"]), str(row["name"])
    row = conn.execute(
        "SELECT id, name FROM places WHERE kind IN ('public', 'leisure', 'civic') ORDER BY id ASC LIMIT 1"
    ).fetchone()
    return (int(row["id"]), str(row["name"])) if row else (None, "Village Rink")


def _weather(conn: sqlite3.Connection, day: int) -> tuple[str, float]:
    try:
        row = conn.execute("SELECT condition, temp_f FROM weather_days WHERE day = ? LIMIT 1", (day,)).fetchone()
        if row:
            return str(row["condition"] or "clear"), float(row["temp_f"] if row["temp_f"] is not None else 60.0)
    except sqlite3.OperationalError:
        pass
    return "clear", 60.0


def daily_ice_rink(conn: sqlite3.Connection, day: int, seed: str, force: bool = False) -> dict[str, Any]:
    """Potentially host a Seasonal Pond Skate & Roller Social."""
    ensure_ice_rink_schema(conn)
    if conn.execute("SELECT id FROM skate_sessions WHERE day = ? LIMIT 1", (day,)).fetchone() and not force:
        return {"held": False, "reason": "already_held"}
    r = rng_for(seed, f"ice_rink:{day}")
    if not force:
        last = conn.execute("SELECT MAX(day) AS d FROM skate_sessions").fetchone()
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
        if tokens & SKATE_KEYWORDS:
            preferred.append(d)

    host = r.choice(preferred if preferred else everyone)
    skaters = [x for x in everyone if x["id"] != host["id"]]
    r.shuffle(skaters)
    skaters = skaters[: r.randint(min(2, len(skaters)), min(8, len(skaters)))]

    year, season = date_of(day)[0], season_of(day)
    cond, temp_f = _weather(conn, day)
    outdoor_ice = (season == "winter" or temp_f <= 34.0) and cond in ICE_WEATHER
    mode = "pond_ice" if outdoor_ice else "indoor_roller"
    theme = r.choice(THEMES)
    place_id, place_name = _pick_place(conn, outdoor_ice)

    tips_cents = 0
    for sk in skaters:
        conn.execute(
            "UPDATE agent_state SET fun = MIN(100, fun + 6), social = MIN(100, social + 4), "
            "stress = MAX(0, stress - 3) WHERE agent_id = ?",
            (sk["id"],),
        )
        if sk["money_cents"] >= MIN_TIP_WALLET_CENTS and r.random() < 0.65:
            conn.execute(
                "UPDATE agent_state SET money_cents = money_cents - ? WHERE agent_id = ?",
                (TIP_CENTS, sk["id"]),
            )
            conn.execute(
                "UPDATE agent_state SET money_cents = money_cents + ? WHERE agent_id = ?",
                (TIP_CENTS, host["id"]),
            )
            tips_cents += TIP_CENTS

    conn.execute(
        "UPDATE agent_state SET fun = MIN(100, fun + 6), stress = MAX(0, stress - 2) WHERE agent_id = ?",
        (host["id"],),
    )

    skater_count = len(skaters) + 1
    summary = (
        f"{host['name']} hosted {theme} ({mode.replace('_', ' ')}) at {place_name} "
        f"for {skater_count} skaters (${tips_cents / 100:.2f} cocoa/skate tips)."
    )
    conn.execute(
        """INSERT INTO skate_sessions
           (day, year, season, theme, mode, weather_condition, host_agent_id,
            place_id, skater_count, tips_cents, summary)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (day, year, season, theme, mode, cond, host["id"], place_id, skater_count, tips_cents, summary),
    )
    emit(
        conn, day * TICKS_PER_DAY, "ice_rink_session",
        place_id=place_id, a=host["id"],
        importance=MAJOR if skater_count >= 7 else NOTABLE,
        theme=theme, mode=mode, skater_count=skater_count, tips_cents=tips_cents, summary=summary,
    )
    return {
        "held": True,
        "theme": theme,
        "mode": mode,
        "skater_count": skater_count,
        "tips_cents": tips_cents,
        "summary": summary,
    }


def list_sessions(conn: sqlite3.Connection, limit: int = 20) -> list[dict[str, Any]]:
    ensure_ice_rink_schema(conn)
    rows = conn.execute(
        """SELECT s.*, a.name AS host_name, p.name AS place_name
           FROM skate_sessions s
           LEFT JOIN agents a ON a.id = s.host_agent_id
           LEFT JOIN places p ON p.id = s.place_id
           ORDER BY s.day DESC, s.id DESC LIMIT ?""",
        (limit,),
    ).fetchall()
    return [dict(row) for row in rows]


def ice_rink_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    ensure_ice_rink_schema(conn)
    stats = conn.execute(
        """SELECT COUNT(*) AS total_sessions,
                  COALESCE(SUM(CASE WHEN mode = 'pond_ice' THEN 1 ELSE 0 END), 0) AS pond_ice_count,
                  COALESCE(SUM(skater_count), 0) AS total_skaters,
                  COALESCE(SUM(tips_cents), 0) AS total_tips_cents
           FROM skate_sessions"""
    ).fetchone()
    return {
        "total_sessions": int(stats["total_sessions"]) if stats else 0,
        "pond_ice_count": int(stats["pond_ice_count"]) if stats else 0,
        "total_skaters": int(stats["total_skaters"]) if stats else 0,
        "total_tips_cents": int(stats["total_tips_cents"]) if stats else 0,
        "sessions": list_sessions(conn, limit=20),
    }
