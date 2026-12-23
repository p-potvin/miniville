"""Meadow Kite Flyers & Wind Festival (v0.95).

Every 12-18 days, neighbors gather to fly box kites, deltas, and ribbon
streamers. Fair breezy or clear weather in spring/summer/autumn flies outdoors
at Lush Meadow Park; storm, rain, snow, or winter moves indoors to Miniville
Community Center for a kite-building workshop. Conserved $4 kite-kit sales
transfer strictly ``flyer -> maker``.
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
P_SCHEDULE_IN_WINDOW = 0.36

KIT_PRICE_CENTS = 400
MIN_BUYER_WALLET_CENTS = 2_500
FLY_WEATHER = frozenset({"clear", "breezy"})

KITE_STYLES: tuple[str, ...] = (
    "Cedar Box Kite",
    "Painted Delta",
    "Rainbow Parafoil",
    "Diamond Paper Kite",
    "Dual-Line Stunt Kite",
)

KITE_KEYWORDS = frozenset({
    "kites", "outdoors", "wind", "sailing", "crafts",
    "woodworking", "painting", "hiking", "sports", "park",
})


def ensure_kite_club_schema(conn: sqlite3.Connection) -> None:
    """Create the `kite_meets` table and index if absent."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS kite_meets (
            id                INTEGER PRIMARY KEY AUTOINCREMENT,
            day               INTEGER NOT NULL,
            year              INTEGER NOT NULL,
            season            TEXT NOT NULL,
            kite_style        TEXT NOT NULL,
            mode              TEXT NOT NULL,
            weather_condition TEXT NOT NULL,
            maker_agent_id    INTEGER REFERENCES agents(id),
            place_id          INTEGER REFERENCES places(id),
            flyer_count       INTEGER NOT NULL DEFAULT 0,
            revenue_cents     INTEGER NOT NULL DEFAULT 0,
            summary           TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_kite_meets_day ON kite_meets(day DESC)"
    )


def _pick_place(conn: sqlite3.Connection, outdoor: bool) -> tuple[int | None, str]:
    names = ("Lush Meadow Park", "Lakeshore Marina") if outdoor else ("Miniville Community Center", "Town Library")
    for nm in names:
        row = conn.execute("SELECT id, name FROM places WHERE name = ? LIMIT 1", (nm,)).fetchone()
        if row:
            return int(row["id"]), str(row["name"])
    row = conn.execute(
        "SELECT id, name FROM places WHERE kind IN ('public', 'leisure', 'civic') ORDER BY id ASC LIMIT 1"
    ).fetchone()
    return (int(row["id"]), str(row["name"])) if row else (None, "Meadow Hill")


def _weather(conn: sqlite3.Connection, day: int) -> str:
    try:
        row = conn.execute("SELECT condition FROM weather_days WHERE day = ? LIMIT 1", (day,)).fetchone()
        if row and row["condition"]:
            return str(row["condition"])
    except sqlite3.OperationalError:
        pass
    return "clear"


def daily_kite_club(conn: sqlite3.Connection, day: int, seed: str, force: bool = False) -> dict[str, Any]:
    """Potentially host a Meadow Kite Flyers & Wind Festival meet."""
    ensure_kite_club_schema(conn)
    if conn.execute("SELECT id FROM kite_meets WHERE day = ? LIMIT 1", (day,)).fetchone() and not force:
        return {"held": False, "reason": "already_held"}
    r = rng_for(seed, f"kite_club:{day}")
    if not force:
        last = conn.execute("SELECT MAX(day) AS d FROM kite_meets").fetchone()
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
        if tokens & KITE_KEYWORDS:
            preferred.append(d)

    maker = r.choice(preferred if preferred else everyone)
    flyers = [x for x in everyone if x["id"] != maker["id"]]
    r.shuffle(flyers)
    flyers = flyers[: r.randint(min(2, len(flyers)), min(7, len(flyers)))]

    year, season = date_of(day)[0], season_of(day)
    cond = _weather(conn, day)
    outdoor = season in ("spring", "summer", "autumn") and cond in FLY_WEATHER
    mode = "outdoor_meadow" if outdoor else "indoor_workshop"
    kite_style = r.choice(KITE_STYLES)
    place_id, place_name = _pick_place(conn, outdoor)

    revenue_cents = 0
    for fl in flyers:
        conn.execute(
            "UPDATE agent_state SET fun = MIN(100, fun + 6), social = MIN(100, social + 3), "
            "stress = MAX(0, stress - 3) WHERE agent_id = ?",
            (fl["id"],),
        )
        if fl["money_cents"] >= MIN_BUYER_WALLET_CENTS and r.random() < 0.65:
            conn.execute(
                "UPDATE agent_state SET money_cents = money_cents - ? WHERE agent_id = ?",
                (KIT_PRICE_CENTS, fl["id"]),
            )
            conn.execute(
                "UPDATE agent_state SET money_cents = money_cents + ? WHERE agent_id = ?",
                (KIT_PRICE_CENTS, maker["id"]),
            )
            revenue_cents += KIT_PRICE_CENTS

    conn.execute(
        "UPDATE agent_state SET fun = MIN(100, fun + 5), stress = MAX(0, stress - 2) WHERE agent_id = ?",
        (maker["id"],),
    )

    flyer_count = len(flyers) + 1
    summary = (
        f"{maker['name']} led {kite_style} ({mode.replace('_', ' ')}) at {place_name} "
        f"with {flyer_count} flyers (${revenue_cents / 100:.2f} kit sales)."
    )
    conn.execute(
        """INSERT INTO kite_meets
           (day, year, season, kite_style, mode, weather_condition, maker_agent_id,
            place_id, flyer_count, revenue_cents, summary)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (day, year, season, kite_style, mode, cond, maker["id"], place_id, flyer_count, revenue_cents, summary),
    )
    emit(
        conn, day * TICKS_PER_DAY, "kite_club_meet",
        place_id=place_id, a=maker["id"],
        importance=MAJOR if flyer_count >= 7 else NOTABLE,
        kite_style=kite_style, mode=mode, flyer_count=flyer_count,
        revenue_cents=revenue_cents, summary=summary,
    )
    return {
        "held": True,
        "kite_style": kite_style,
        "mode": mode,
        "flyer_count": flyer_count,
        "revenue_cents": revenue_cents,
        "summary": summary,
    }


def list_meets(conn: sqlite3.Connection, limit: int = 20) -> list[dict[str, Any]]:
    ensure_kite_club_schema(conn)
    rows = conn.execute(
        """SELECT k.*, a.name AS maker_name, p.name AS place_name
           FROM kite_meets k
           LEFT JOIN agents a ON a.id = k.maker_agent_id
           LEFT JOIN places p ON p.id = k.place_id
           ORDER BY k.day DESC, k.id DESC LIMIT ?""",
        (limit,),
    ).fetchall()
    return [dict(row) for row in rows]


def kite_club_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    ensure_kite_club_schema(conn)
    stats = conn.execute(
        """SELECT COUNT(*) AS total_meets,
                  COALESCE(SUM(CASE WHEN mode = 'outdoor_meadow' THEN 1 ELSE 0 END), 0) AS outdoor_count,
                  COALESCE(SUM(flyer_count), 0) AS total_flyers,
                  COALESCE(SUM(revenue_cents), 0) AS total_revenue_cents
           FROM kite_meets"""
    ).fetchone()
    return {
        "total_meets": int(stats["total_meets"]) if stats else 0,
        "outdoor_count": int(stats["outdoor_count"]) if stats else 0,
        "total_flyers": int(stats["total_flyers"]) if stats else 0,
        "total_revenue_cents": int(stats["total_revenue_cents"]) if stats else 0,
        "meets": list_meets(conn, limit=20),
    }
