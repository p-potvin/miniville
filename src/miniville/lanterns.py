"""River Lantern Vigil & Seasonal Solstice Walk (v0.82).

At each solstice and equinox (plus occasional moonlit memorial nights),
residents float handmade paper lanterns along the riverfront at Lakeshore
Marina or Old Mill Quarter. Walkers contribute a strictly conserved $2
paper-lantern craft fee (``walker -> host``, 100% conserved) and enjoy deep
stress relief and community warmth.
"""
from __future__ import annotations

import sqlite3
from typing import Any

from .events import MAJOR, NOTABLE, emit
from .rng import rng_for
from .seasons import date_of, season_of
from .timekeeper import TICKS_PER_DAY

LANTERN_FEE_CENTS = 200
MIN_WALLET_CENTS = 2_000
SOLSTICE_DAYS = frozenset({79, 171, 265, 355})
VIGIL_INTERVAL_MIN = 32
VIGIL_INTERVAL_MAX = 46


def ensure_lanterns_schema(conn: sqlite3.Connection) -> None:
    """Create the `lantern_vigils` table and index if absent."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS lantern_vigils (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            day             INTEGER NOT NULL,
            year            INTEGER NOT NULL,
            season          TEXT NOT NULL,
            occasion        TEXT NOT NULL,
            host_agent_id   INTEGER REFERENCES agents(id),
            place_id        INTEGER REFERENCES places(id),
            lanterns_count  INTEGER NOT NULL DEFAULT 0,
            craft_fee_cents INTEGER NOT NULL DEFAULT 0,
            summary         TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_lantern_vigils_day ON lantern_vigils(day DESC)"
    )


def _pick_riverfront(conn: sqlite3.Connection) -> tuple[int | None, str]:
    for nm in ("Lakeshore Marina", "Riverside Park", "Lush Meadow Park"):
        row = conn.execute(
            "SELECT id, name FROM places WHERE name = ? LIMIT 1", (nm,)
        ).fetchone()
        if row:
            return int(row["id"]), str(row["name"])
    row = conn.execute(
        "SELECT id, name FROM places WHERE kind IN ('public', 'leisure', 'civic') "
        "ORDER BY id ASC LIMIT 1"
    ).fetchone()
    if row:
        return int(row["id"]), str(row["name"])
    return None, "Lakeshore Riverfront"


def _occasion_for(day: int, doy: int) -> str:
    if doy == 79:
        return "spring_equinox"
    if doy == 171:
        return "summer_solstice"
    if doy == 265:
        return "autumn_equinox"
    if doy == 355:
        return "winter_solstice"
    return "remembrance_walk"


def daily_lanterns(conn: sqlite3.Connection, day: int, seed: str, force: bool = False) -> dict[str, Any]:
    """Potentially hold a river lantern vigil or solstice walk."""
    ensure_lanterns_schema(conn)
    existing = conn.execute(
        "SELECT id FROM lantern_vigils WHERE day = ? LIMIT 1", (day,)
    ).fetchone()
    if existing and not force:
        return {"held": False, "reason": "already_held"}

    doy = day % 365
    is_solstice = doy in SOLSTICE_DAYS
    r = rng_for(seed, f"lanterns:{day}")

    if not force and not is_solstice:
        last = conn.execute("SELECT MAX(day) AS d FROM lantern_vigils").fetchone()
        last_day = int(last["d"]) if last and last["d"] is not None else -VIGIL_INTERVAL_MAX
        gap = day - last_day
        if gap < VIGIL_INTERVAL_MIN:
            return {"held": False, "reason": "cooldown"}
        if gap < VIGIL_INTERVAL_MAX and r.random() > 0.25:
            return {"held": False, "reason": "skipped"}

    rows = conn.execute(
        """SELECT a.id, a.name, COALESCE(s.money_cents, 0) AS money_cents
           FROM agents a
           LEFT JOIN agent_state s ON s.agent_id = a.id
           WHERE a.alive = 1 AND a.is_child = 0
           ORDER BY a.id ASC"""
    ).fetchall()
    if len(rows) < 2:
        return {"held": False, "reason": "not_enough_people"}

    pool = [
        {"id": int(x["id"]), "name": str(x["name"]), "money_cents": int(x["money_cents"])}
        for x in rows
    ]
    r.shuffle(pool)
    host = pool[0]
    upper = min(10, len(pool))
    walkers = pool[1 : r.randint(min(2, upper), upper)]

    year = date_of(day)[0]
    season = season_of(day)
    occasion = _occasion_for(day, doy)
    place_id, place_name = _pick_riverfront(conn)

    craft_fee_cents = 0
    for w in walkers:
        conn.execute(
            "UPDATE agent_state SET fun = MIN(100, fun + 5), social = MIN(100, social + 4), "
            "stress = MAX(0, stress - 6) WHERE agent_id = ?",
            (w["id"],),
        )
        if w["money_cents"] >= MIN_WALLET_CENTS:
            conn.execute(
                "UPDATE agent_state SET money_cents = money_cents - ? WHERE agent_id = ?",
                (LANTERN_FEE_CENTS, w["id"]),
            )
            conn.execute(
                "UPDATE agent_state SET money_cents = money_cents + ? WHERE agent_id = ?",
                (LANTERN_FEE_CENTS, host["id"]),
            )
            craft_fee_cents += LANTERN_FEE_CENTS

    conn.execute(
        "UPDATE agent_state SET fun = MIN(100, fun + 6), social = MIN(100, social + 4), "
        "stress = MAX(0, stress - 6) WHERE agent_id = ?",
        (host["id"],),
    )

    lanterns_count = len(walkers) + 1
    label = occasion.replace("_", " ").title()
    summary = (
        f"{host['name']} led the {label} lantern walk at {place_name}, setting "
        f"{lanterns_count} paper lanterns adrift (${craft_fee_cents / 100:.2f} craft supplies)."
    )

    conn.execute(
        """INSERT INTO lantern_vigils
           (day, year, season, occasion, host_agent_id, place_id,
            lanterns_count, craft_fee_cents, summary)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            day, year, season, occasion, host["id"], place_id,
            lanterns_count, craft_fee_cents, summary,
        ),
    )

    emit(
        conn,
        day * TICKS_PER_DAY,
        "lantern_vigil",
        place_id=place_id,
        a=host["id"],
        importance=MAJOR if is_solstice else NOTABLE,
        occasion=occasion,
        lanterns_count=lanterns_count,
        craft_fee_cents=craft_fee_cents,
        summary=summary,
    )

    return {
        "held": True,
        "occasion": occasion,
        "lanterns_count": lanterns_count,
        "craft_fee_cents": craft_fee_cents,
        "summary": summary,
    }


def list_vigils(conn: sqlite3.Connection, limit: int = 20) -> list[dict[str, Any]]:
    ensure_lanterns_schema(conn)
    rows = conn.execute(
        """SELECT l.*, a.name AS host_name, p.name AS place_name
           FROM lantern_vigils l
           LEFT JOIN agents a ON a.id = l.host_agent_id
           LEFT JOIN places p ON p.id = l.place_id
           ORDER BY l.day DESC, l.id DESC
           LIMIT ?""",
        (limit,),
    ).fetchall()
    return [dict(r) for r in rows]


def lanterns_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    ensure_lanterns_schema(conn)
    stats = conn.execute(
        """SELECT COUNT(*) AS total_vigils,
                  COALESCE(SUM(lanterns_count), 0) AS total_lanterns,
                  COALESCE(SUM(craft_fee_cents), 0) AS total_craft_fee_cents
           FROM lantern_vigils"""
    ).fetchone()
    return {
        "total_vigils": int(stats["total_vigils"]) if stats else 0,
        "total_lanterns": int(stats["total_lanterns"]) if stats else 0,
        "total_craft_fee_cents": int(stats["total_craft_fee_cents"]) if stats else 0,
        "vigils": list_vigils(conn, limit=20),
    }
