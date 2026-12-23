"""Town Darkroom, Photography Circle & Postcard Press (v0.74).

Every 11-18 days, local photographers develop silver-gelatin prints or town
postcards capturing landmarks, seasonal weather moments, or street scenes.
Prints sell directly wallet-to-wallet from collectors to the photographer
(``buyer -> photographer``, 100% conserved), and dramatic weather shots are
featured on the Gazette photo desk.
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
MAX_CADENCE_DAYS = 18
P_SCHEDULE_IN_WINDOW = 0.35

PRINT_PRICE_CENTS = 500
MIN_BUYER_WALLET_CENTS = 3_000
DRAMATIC_WEATHER = frozenset({"storm", "blizzard", "fog", "heatwave"})

SUBJECT_TITLES: dict[str, tuple[str, ...]] = {
    "landmark_study": (
        "First Light Over",
        "Copper Shadows at",
        "Quiet Evening Outside",
        "Brick & Lanterns:",
    ),
    "weather_moment": (
        "After the Squall:",
        "Silver Mist Over",
        "Blue Hour Through",
        "Frost on the Glass at",
    ),
    "street_portrait": (
        "Saturday Market Along",
        "Voices on the Porch at",
        "Late Shift Lights at",
        "Postcards from",
    ),
}

PHOTO_KEYWORDS = frozenset({
    "photography", "art", "painting", "sketching", "journalism",
    "history", "travel", "writing", "design", "film",
})


def ensure_postcards_schema(conn: sqlite3.Connection) -> None:
    """Create the `postcards` table and index if absent."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS postcards (
            id                    INTEGER PRIMARY KEY AUTOINCREMENT,
            day                   INTEGER NOT NULL,
            year                  INTEGER NOT NULL,
            season                TEXT NOT NULL,
            title                 TEXT NOT NULL,
            subject_kind          TEXT NOT NULL,
            weather_condition     TEXT NOT NULL,
            photographer_agent_id INTEGER REFERENCES agents(id),
            place_id              INTEGER REFERENCES places(id),
            prints_sold           INTEGER NOT NULL DEFAULT 0,
            revenue_cents         INTEGER NOT NULL DEFAULT 0,
            published_in_gazette  INTEGER NOT NULL DEFAULT 0,
            summary               TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_postcards_day ON postcards(day DESC)"
    )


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


def _pick_place(conn: sqlite3.Connection, r) -> tuple[int | None, str]:
    rows = conn.execute(
        "SELECT id, name FROM places WHERE kind IN ('public', 'civic', 'leisure', 'food', 'shop') "
        "ORDER BY id ASC LIMIT 24"
    ).fetchall()
    if not rows:
        return None, "Main Street"
    chosen = r.choice(rows)
    return int(chosen["id"]), str(chosen["name"])


def _pick_photographer_and_buyers(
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
        if tokens & PHOTO_KEYWORDS:
            preferred.append(d)

    photographer = r.choice(preferred if preferred else everyone)
    buyers = [
        x for x in everyone
        if x["id"] != photographer["id"] and x["money_cents"] >= MIN_BUYER_WALLET_CENTS
    ]
    r.shuffle(buyers)
    return photographer, buyers[: r.randint(1, 5)]


def daily_postcards(conn: sqlite3.Connection, day: int, seed: str, force: bool = False) -> dict[str, Any]:
    """Potentially develop and publish a new town postcard print series."""
    ensure_postcards_schema(conn)
    existing = conn.execute(
        "SELECT id FROM postcards WHERE day = ? LIMIT 1", (day,)
    ).fetchone()
    if existing and not force:
        return {"published": False, "reason": "already_published"}

    r = rng_for(seed, f"postcards:{day}")
    if not force:
        last = conn.execute("SELECT MAX(day) AS d FROM postcards").fetchone()
        last_day = int(last["d"]) if last and last["d"] is not None else -MAX_CADENCE_DAYS
        gap = day - last_day
        if gap < MIN_CADENCE_DAYS:
            return {"published": False, "reason": "cooldown"}
        if gap < MAX_CADENCE_DAYS and r.random() > P_SCHEDULE_IN_WINDOW:
            return {"published": False, "reason": "skipped"}

    photographer, buyers = _pick_photographer_and_buyers(conn, r)
    if not photographer:
        return {"published": False, "reason": "no_photographer"}

    year = date_of(day)[0]
    season = season_of(day)
    cond = _weather_condition(conn, day)
    place_id, place_name = _pick_place(conn, r)

    if cond in DRAMATIC_WEATHER:
        subject_kind = "weather_moment"
    else:
        subject_kind = r.choice(("landmark_study", "street_portrait"))

    prefix = r.choice(SUBJECT_TITLES[subject_kind])
    title = f"{prefix} {place_name}"

    prints_sold = 0
    revenue_cents = 0
    for b in buyers:
        conn.execute(
            "UPDATE agent_state SET money_cents = money_cents - ?, fun = MIN(100, fun + 3) "
            "WHERE agent_id = ?",
            (PRINT_PRICE_CENTS, b["id"]),
        )
        conn.execute(
            "UPDATE agent_state SET money_cents = money_cents + ? WHERE agent_id = ?",
            (PRINT_PRICE_CENTS, photographer["id"]),
        )
        prints_sold += 1
        revenue_cents += PRINT_PRICE_CENTS

    published_in_gazette = 1 if (cond in DRAMATIC_WEATHER or prints_sold >= 4) else 0

    conn.execute(
        "UPDATE agent_state SET fun = MIN(100, fun + 4), stress = MAX(0, stress - 2) "
        "WHERE agent_id = ?",
        (photographer["id"],),
    )

    gaz_note = " (featured in the Gazette)" if published_in_gazette else ""
    summary = (
        f"{photographer['name']} released postcard \"{title}\" ({cond}), selling "
        f"{prints_sold} prints for ${revenue_cents / 100:.2f}{gaz_note}."
    )

    conn.execute(
        """INSERT INTO postcards
           (day, year, season, title, subject_kind, weather_condition,
            photographer_agent_id, place_id, prints_sold, revenue_cents,
            published_in_gazette, summary)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            day, year, season, title, subject_kind, cond,
            photographer["id"], place_id, prints_sold, revenue_cents,
            published_in_gazette, summary,
        ),
    )

    emit(
        conn,
        day * TICKS_PER_DAY,
        "postcard_published",
        place_id=place_id,
        a=photographer["id"],
        importance=MAJOR if published_in_gazette else NOTABLE,
        title=title,
        subject_kind=subject_kind,
        prints_sold=prints_sold,
        revenue_cents=revenue_cents,
        published_in_gazette=bool(published_in_gazette),
        summary=summary,
    )

    return {
        "published": True,
        "title": title,
        "subject_kind": subject_kind,
        "prints_sold": prints_sold,
        "revenue_cents": revenue_cents,
        "published_in_gazette": bool(published_in_gazette),
        "summary": summary,
    }


def list_postcards(conn: sqlite3.Connection, limit: int = 20) -> list[dict[str, Any]]:
    ensure_postcards_schema(conn)
    rows = conn.execute(
        """SELECT p.*, a.name AS photographer_name, pl.name AS place_name
           FROM postcards p
           LEFT JOIN agents a ON a.id = p.photographer_agent_id
           LEFT JOIN places pl ON pl.id = p.place_id
           ORDER BY p.day DESC, p.id DESC
           LIMIT ?""",
        (limit,),
    ).fetchall()
    return [dict(r) for r in rows]


def postcards_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    ensure_postcards_schema(conn)
    stats = conn.execute(
        """SELECT COUNT(*) AS total_series,
                  COALESCE(SUM(prints_sold), 0) AS total_prints_sold,
                  COALESCE(SUM(revenue_cents), 0) AS total_revenue_cents,
                  COALESCE(SUM(published_in_gazette), 0) AS gazette_features
           FROM postcards"""
    ).fetchone()
    return {
        "total_series": int(stats["total_series"]) if stats else 0,
        "total_prints_sold": int(stats["total_prints_sold"]) if stats else 0,
        "total_revenue_cents": int(stats["total_revenue_cents"]) if stats else 0,
        "gazette_features": int(stats["gazette_features"]) if stats else 0,
        "postcards": list_postcards(conn, limit=20),
    }
