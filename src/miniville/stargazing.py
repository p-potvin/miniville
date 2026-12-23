"""Rooftop Stargazing & Comet Watch (v0.97).

Every 12-19 days, amateur astronomers host a night-sky gathering. Clear skies
set up telescopes outdoors at Lush Meadow Park or Lakeshore Marina; cloudy,
rainy, or stormy nights shift indoors to Town Library or Miniville Community
Center for a constellation & planetarium talk. Conserved $3 star-chart tips
transfer strictly ``viewer -> guide``.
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
MAX_CADENCE_DAYS = 19
P_SCHEDULE_IN_WINDOW = 0.35

TIP_CENTS = 300
MIN_TIP_WALLET_CENTS = 2_500
CLEAR_WEATHER = frozenset({"clear", "breezy"})

SKY_TARGETS: tuple[str, ...] = (
    "Saturn's Rings & Moons",
    "Perseid Meteor Watch",
    "Orion Nebula Cluster",
    "Crescent Moon Craters",
    "Pleiades & Jupiter",
)

ASTRO_KEYWORDS = frozenset({
    "astronomy", "stargazing", "science", "physics", "telescopes",
    "photography", "nature", "camping", "outdoors", "reading",
})


def ensure_stargazing_schema(conn: sqlite3.Connection) -> None:
    """Create the `stargazing_nights` table and index if absent."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS stargazing_nights (
            id                INTEGER PRIMARY KEY AUTOINCREMENT,
            day               INTEGER NOT NULL,
            year              INTEGER NOT NULL,
            season            TEXT NOT NULL,
            sky_target        TEXT NOT NULL,
            mode              TEXT NOT NULL,
            weather_condition TEXT NOT NULL,
            guide_agent_id    INTEGER REFERENCES agents(id),
            place_id          INTEGER REFERENCES places(id),
            viewer_count      INTEGER NOT NULL DEFAULT 0,
            tips_cents        INTEGER NOT NULL DEFAULT 0,
            summary           TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_stargazing_nights_day ON stargazing_nights(day DESC)"
    )


def _pick_place(conn: sqlite3.Connection, outdoor: bool) -> tuple[int | None, str]:
    names = ("Lush Meadow Park", "Lakeshore Marina") if outdoor else ("Town Library", "Miniville Community Center")
    for nm in names:
        row = conn.execute("SELECT id, name FROM places WHERE name = ? LIMIT 1", (nm,)).fetchone()
        if row:
            return int(row["id"]), str(row["name"])
    row = conn.execute(
        "SELECT id, name FROM places WHERE kind IN ('public', 'civic', 'leisure') ORDER BY id ASC LIMIT 1"
    ).fetchone()
    return (int(row["id"]), str(row["name"])) if row else (None, "Observatory Lawn")


def _weather(conn: sqlite3.Connection, day: int) -> str:
    try:
        row = conn.execute("SELECT condition FROM weather_days WHERE day = ? LIMIT 1", (day,)).fetchone()
        if row and row["condition"]:
            return str(row["condition"])
    except sqlite3.OperationalError:
        pass
    return "clear"


def daily_stargazing(conn: sqlite3.Connection, day: int, seed: str, force: bool = False) -> dict[str, Any]:
    """Potentially host a Rooftop Stargazing & Comet Watch night."""
    ensure_stargazing_schema(conn)
    if conn.execute("SELECT id FROM stargazing_nights WHERE day = ? LIMIT 1", (day,)).fetchone() and not force:
        return {"held": False, "reason": "already_held"}
    r = rng_for(seed, f"stargazing:{day}")
    if not force:
        last = conn.execute("SELECT MAX(day) AS d FROM stargazing_nights").fetchone()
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
        if tokens & ASTRO_KEYWORDS:
            preferred.append(d)

    guide = r.choice(preferred if preferred else everyone)
    viewers = [x for x in everyone if x["id"] != guide["id"]]
    r.shuffle(viewers)
    viewers = viewers[: r.randint(min(2, len(viewers)), min(8, len(viewers)))]

    year, season = date_of(day)[0], season_of(day)
    cond = _weather(conn, day)
    outdoor = cond in CLEAR_WEATHER
    mode = "telescope_watch" if outdoor else "planetarium_talk"
    sky_target = r.choice(SKY_TARGETS)
    place_id, place_name = _pick_place(conn, outdoor)

    tips_cents = 0
    for vw in viewers:
        conn.execute(
            "UPDATE agent_state SET fun = MIN(100, fun + 5), social = MIN(100, social + 3), "
            "stress = MAX(0, stress - 4) WHERE agent_id = ?",
            (vw["id"],),
        )
        if vw["money_cents"] >= MIN_TIP_WALLET_CENTS and r.random() < 0.65:
            conn.execute(
                "UPDATE agent_state SET money_cents = money_cents - ? WHERE agent_id = ?",
                (TIP_CENTS, vw["id"]),
            )
            conn.execute(
                "UPDATE agent_state SET money_cents = money_cents + ? WHERE agent_id = ?",
                (TIP_CENTS, guide["id"]),
            )
            tips_cents += TIP_CENTS

    conn.execute(
        "UPDATE agent_state SET fun = MIN(100, fun + 5), stress = MAX(0, stress - 3) WHERE agent_id = ?",
        (guide["id"],),
    )

    viewer_count = len(viewers) + 1
    summary = (
        f"{guide['name']} guided {sky_target} ({mode.replace('_', ' ')}) at {place_name} "
        f"for {viewer_count} viewers (${tips_cents / 100:.2f} star-chart tips)."
    )
    conn.execute(
        """INSERT INTO stargazing_nights
           (day, year, season, sky_target, mode, weather_condition, guide_agent_id,
            place_id, viewer_count, tips_cents, summary)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (day, year, season, sky_target, mode, cond, guide["id"], place_id, viewer_count, tips_cents, summary),
    )
    emit(
        conn, day * TICKS_PER_DAY, "stargazing_night",
        place_id=place_id, a=guide["id"],
        importance=MAJOR if viewer_count >= 7 else NOTABLE,
        sky_target=sky_target, mode=mode, viewer_count=viewer_count,
        tips_cents=tips_cents, summary=summary,
    )
    return {
        "held": True,
        "sky_target": sky_target,
        "mode": mode,
        "viewer_count": viewer_count,
        "tips_cents": tips_cents,
        "summary": summary,
    }


def list_nights(conn: sqlite3.Connection, limit: int = 20) -> list[dict[str, Any]]:
    ensure_stargazing_schema(conn)
    rows = conn.execute(
        """SELECT s.*, a.name AS guide_name, p.name AS place_name
           FROM stargazing_nights s
           LEFT JOIN agents a ON a.id = s.guide_agent_id
           LEFT JOIN places p ON p.id = s.place_id
           ORDER BY s.day DESC, s.id DESC LIMIT ?""",
        (limit,),
    ).fetchall()
    return [dict(row) for row in rows]


def stargazing_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    ensure_stargazing_schema(conn)
    stats = conn.execute(
        """SELECT COUNT(*) AS total_nights,
                  COALESCE(SUM(CASE WHEN mode = 'telescope_watch' THEN 1 ELSE 0 END), 0) AS telescope_count,
                  COALESCE(SUM(viewer_count), 0) AS total_viewers,
                  COALESCE(SUM(tips_cents), 0) AS total_tips_cents
           FROM stargazing_nights"""
    ).fetchone()
    return {
        "total_nights": int(stats["total_nights"]) if stats else 0,
        "telescope_count": int(stats["telescope_count"]) if stats else 0,
        "total_viewers": int(stats["total_viewers"]) if stats else 0,
        "total_tips_cents": int(stats["total_tips_cents"]) if stats else 0,
        "nights": list_nights(conn, limit=20),
    }
