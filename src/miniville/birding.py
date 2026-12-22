"""Audubon Birding Circle & Migration Almanac (v0.77).

Every 10-16 days, birders walk Lush Meadow Park or Lakeshore Marina to log
seasonal migration counts. Rare sightings emit a ``MAJOR`` event. Severe
weather shifts the circle indoors to an almanac slide lecture. Optional
$2 field-guide tips transfer strictly wallet-to-wallet (``walker -> guide``,
100% conserved).
"""
from __future__ import annotations

import json
import sqlite3
from typing import Any

from .events import MAJOR, NOTABLE, emit
from .rng import rng_for
from .seasons import date_of, season_of
from .timekeeper import TICKS_PER_DAY

MIN_CADENCE_DAYS = 10
MAX_CADENCE_DAYS = 16
P_SCHEDULE_IN_WINDOW = 0.35

GUIDE_TIP_CENTS = 200
MIN_TIP_WALLET_CENTS = 3_000
SEVERE_WEATHER = frozenset({"storm", "blizzard"})

SEASONAL_BIRDS: dict[str, tuple[tuple[str, bool], ...]] = {
    "spring": (("Barn Swallow", False), ("Baltimore Oriole", False), ("Scarlet Tanager", True), ("Wood Thrush", False)),
    "summer": (("Great Blue Heron", False), ("Belted Kingfisher", False), ("Osprey", True), ("Ruby-Throated Hummingbird", False)),
    "autumn": (("Sandhill Crane", True), ("Northern Harrier", False), ("White-Throated Sparrow", False), ("Cedar Waxwing", False)),
    "winter": (("Snowy Owl", True), ("Red-Breasted Nuthatch", False), ("Evening Grosbeak", True), ("Dark-Eyed Junco", False)),
}

BIRD_KEYWORDS = frozenset({
    "birding", "birdwatching", "nature", "hiking", "outdoors",
    "photography", "science", "ecology", "camping", "wildlife",
})


def ensure_birding_schema(conn: sqlite3.Connection) -> None:
    """Create the `birding_walks` table and index if absent."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS birding_walks (
            id                INTEGER PRIMARY KEY AUTOINCREMENT,
            day               INTEGER NOT NULL,
            year              INTEGER NOT NULL,
            season            TEXT NOT NULL,
            species_spotted   TEXT NOT NULL,
            is_rare           INTEGER NOT NULL DEFAULT 0,
            total_count       INTEGER NOT NULL DEFAULT 0,
            weather_condition TEXT NOT NULL,
            mode              TEXT NOT NULL,
            guide_agent_id    INTEGER REFERENCES agents(id),
            place_id          INTEGER REFERENCES places(id),
            tips_cents        INTEGER NOT NULL DEFAULT 0,
            summary           TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_birding_walks_day ON birding_walks(day DESC)"
    )


def _pick_place(conn: sqlite3.Connection, indoor: bool) -> tuple[int | None, str]:
    names = (
        ("Miniville Public Library", "Miniville Community Center")
        if indoor
        else ("Lush Meadow Park", "Lakeshore Marina", "Greenhill Conservatory")
    )
    for nm in names:
        row = conn.execute(
            "SELECT id, name FROM places WHERE name = ? LIMIT 1", (nm,)
        ).fetchone()
        if row:
            return int(row["id"]), str(row["name"])
    row = conn.execute(
        "SELECT id, name FROM places WHERE kind IN ('public', 'civic', 'leisure') "
        "ORDER BY id ASC LIMIT 1"
    ).fetchone()
    if row:
        return int(row["id"]), str(row["name"])
    return None, "Lush Meadow Park"


def _weather_condition(conn: sqlite3.Connection, day: int) -> str:
    try:
        row = conn.execute(
            "SELECT condition FROM weather_days WHERE day = ? LIMIT 1", (day,)
        ).fetchone()
        if row and row["condition"]:
            return str(row["condition"])
    except sqlite3.OperationalError:
        pass
    return "clear"


def _pick_guide_and_walkers(
    conn: sqlite3.Connection, r
) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    rows = conn.execute(
        """SELECT a.id, a.name, a.hobbies_json, a.skills_json,
                  COALESCE(s.money_cents, 0) AS money_cents
           FROM agents a
           LEFT JOIN agent_state s ON s.agent_id = a.id
           WHERE a.alive = 1 AND a.is_child = 0
           ORDER BY a.id ASC"""
    ).fetchall()
    if not rows:
        return None, []
    preferred: list[dict[str, Any]] = []
    everyone: list[dict[str, Any]] = []
    for row in rows:
        d = {
            "id": int(row["id"]),
            "name": str(row["name"]),
            "money_cents": int(row["money_cents"]),
        }
        everyone.append(d)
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
        if tokens & BIRD_KEYWORDS:
            preferred.append(d)

    guide = r.choice(preferred if preferred else everyone)
    walkers = [
        x for x in everyone
        if x["id"] != guide["id"]
    ]
    r.shuffle(walkers)
    return guide, walkers[: r.randint(2, 6)]


def daily_birding(conn: sqlite3.Connection, day: int, seed: str, force: bool = False) -> dict[str, Any]:
    """Potentially run a dawn birding walk or indoor migration talk."""
    ensure_birding_schema(conn)
    existing = conn.execute(
        "SELECT id FROM birding_walks WHERE day = ? LIMIT 1", (day,)
    ).fetchone()
    if existing and not force:
        return {"held": False, "reason": "already_held"}

    r = rng_for(seed, f"birding:{day}")
    if not force:
        last = conn.execute("SELECT MAX(day) AS d FROM birding_walks").fetchone()
        last_day = int(last["d"]) if last and last["d"] is not None else -MAX_CADENCE_DAYS
        gap = day - last_day
        if gap < MIN_CADENCE_DAYS:
            return {"held": False, "reason": "cooldown"}
        if gap < MAX_CADENCE_DAYS and r.random() > P_SCHEDULE_IN_WINDOW:
            return {"held": False, "reason": "skipped"}

    guide, walkers = _pick_guide_and_walkers(conn, r)
    if not guide:
        return {"held": False, "reason": "no_guide"}

    year = date_of(day)[0]
    season = season_of(day)
    cond = _weather_condition(conn, day)
    indoor = cond in SEVERE_WEATHER
    mode = "indoor_talk" if indoor else "dawn_walk"
    place_id, place_name = _pick_place(conn, indoor)

    catalog = SEASONAL_BIRDS.get(season, SEASONAL_BIRDS["spring"])
    species, is_rare = r.choice(catalog)
    total_count = 0 if indoor else r.randint(6, 28)

    tips_cents = 0
    for w in walkers:
        conn.execute(
            "UPDATE agent_state SET fun = MIN(100, fun + 4), social = MIN(100, social + 2), "
            "stress = MAX(0, stress - 3) WHERE agent_id = ?",
            (w["id"],),
        )
        if w["money_cents"] >= MIN_TIP_WALLET_CENTS and r.random() < 0.5:
            conn.execute(
                "UPDATE agent_state SET money_cents = money_cents - ? WHERE agent_id = ?",
                (GUIDE_TIP_CENTS, w["id"]),
            )
            conn.execute(
                "UPDATE agent_state SET money_cents = money_cents + ? WHERE agent_id = ?",
                (GUIDE_TIP_CENTS, guide["id"]),
            )
            tips_cents += GUIDE_TIP_CENTS

    conn.execute(
        "UPDATE agent_state SET fun = MIN(100, fun + 5), stress = MAX(0, stress - 3) "
        "WHERE agent_id = ?",
        (guide["id"],),
    )

    if indoor:
        summary = (
            f"{guide['name']} moved the birding circle indoors to {place_name} ({cond}) "
            f"for a migration talk on {species}."
        )
    elif is_rare:
        summary = (
            f"Rare sighting! {guide['name']} and {len(walkers)} birders spotted a {species} "
            f"at {place_name} ({total_count} species logged)."
        )
    else:
        summary = (
            f"{guide['name']} led {len(walkers)} birders at {place_name}, logging "
            f"{total_count} species including {species}."
        )

    conn.execute(
        """INSERT INTO birding_walks
           (day, year, season, species_spotted, is_rare, total_count,
            weather_condition, mode, guide_agent_id, place_id, tips_cents, summary)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            day, year, season, species, 1 if (is_rare and not indoor) else 0,
            total_count, cond, mode, guide["id"], place_id, tips_cents, summary,
        ),
    )

    emit(
        conn,
        day * TICKS_PER_DAY,
        "birding_walk",
        place_id=place_id,
        a=guide["id"],
        importance=MAJOR if (is_rare and not indoor) else NOTABLE,
        species=species,
        is_rare=bool(is_rare and not indoor),
        total_count=total_count,
        mode=mode,
        tips_cents=tips_cents,
        summary=summary,
    )

    return {
        "held": True,
        "mode": mode,
        "species_spotted": species,
        "is_rare": bool(is_rare and not indoor),
        "total_count": total_count,
        "tips_cents": tips_cents,
        "summary": summary,
    }


def list_walks(conn: sqlite3.Connection, limit: int = 20) -> list[dict[str, Any]]:
    ensure_birding_schema(conn)
    rows = conn.execute(
        """SELECT b.*, a.name AS guide_name, p.name AS place_name
           FROM birding_walks b
           LEFT JOIN agents a ON a.id = b.guide_agent_id
           LEFT JOIN places p ON p.id = b.place_id
           ORDER BY b.day DESC, b.id DESC
           LIMIT ?""",
        (limit,),
    ).fetchall()
    return [dict(r) for r in rows]


def birding_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    ensure_birding_schema(conn)
    stats = conn.execute(
        """SELECT COUNT(*) AS total_walks,
                  COALESCE(SUM(is_rare), 0) AS rare_sightings,
                  COALESCE(SUM(total_count), 0) AS total_species_logged,
                  COALESCE(SUM(tips_cents), 0) AS total_tips_cents
           FROM birding_walks"""
    ).fetchone()
    return {
        "total_walks": int(stats["total_walks"]) if stats else 0,
        "rare_sightings": int(stats["rare_sightings"]) if stats else 0,
        "total_species_logged": int(stats["total_species_logged"]) if stats else 0,
        "total_tips_cents": int(stats["total_tips_cents"]) if stats else 0,
        "walks": list_walks(conn, limit=20),
    }
