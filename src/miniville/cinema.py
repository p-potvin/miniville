"""Classic Film Society & Outdoor Movie Nights (v0.80).

Every 10-16 days, residents gather for a classic film screening. Warm, clear
evenings host an ``outdoor_lawn`` projection at Lush Meadow Park; rain, storm,
snow, or blizzard shifts indoors to Grand Theater or Miniville Community
Center. Optional $3 ticket/concession fees transfer strictly
``agent_state -> town_account`` (100% conserved).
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

TICKET_CENTS = 300
MIN_WALLET_CENTS = 2_500
OUTDOOR_WEATHER = frozenset({"clear", "breezy", "overcast"})

FILM_CATALOG: tuple[tuple[str, str, int], ...] = (
    ("The Third Man", "noir", 1949),
    ("Rear Window", "thriller", 1954),
    ("Singin' in the Rain", "musical", 1952),
    ("Casablanca", "romance", 1942),
    ("Local Hero", "comedy", 1983),
    ("My Neighbor Totoro", "animation", 1988),
    ("Roman Holiday", "romance", 1953),
    ("The Red Balloon", "classic", 1956),
)

FILM_KEYWORDS = frozenset({
    "film", "movies", "cinema", "theater", "art",
    "history", "photography", "storytelling", "music", "writing",
})


def ensure_cinema_schema(conn: sqlite3.Connection) -> None:
    """Create the `film_screenings` table and index if absent."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS film_screenings (
            id                INTEGER PRIMARY KEY AUTOINCREMENT,
            day               INTEGER NOT NULL,
            year              INTEGER NOT NULL,
            season            TEXT NOT NULL,
            title             TEXT NOT NULL,
            genre             TEXT NOT NULL,
            release_year      INTEGER NOT NULL,
            mode              TEXT NOT NULL,
            weather_condition TEXT NOT NULL,
            host_agent_id     INTEGER REFERENCES agents(id),
            place_id          INTEGER REFERENCES places(id),
            attendees_count   INTEGER NOT NULL DEFAULT 0,
            tickets_cents     INTEGER NOT NULL DEFAULT 0,
            summary           TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_film_screenings_day ON film_screenings(day DESC)"
    )


def _pick_venue(conn: sqlite3.Connection, outdoor: bool) -> tuple[int | None, str]:
    names = (
        ("Lush Meadow Park", "Lakeshore Marina")
        if outdoor
        else ("Grand Theater", "Miniville Community Center", "Miniville Public Library")
    )
    for nm in names:
        row = conn.execute(
            "SELECT id, name FROM places WHERE name = ? LIMIT 1", (nm,)
        ).fetchone()
        if row:
            return int(row["id"]), str(row["name"])
    row = conn.execute(
        "SELECT id, name FROM places WHERE kind IN ('leisure', 'civic', 'public') "
        "ORDER BY id ASC LIMIT 1"
    ).fetchone()
    if row:
        return int(row["id"]), str(row["name"])
    return None, "Grand Theater"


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


def _pick_host_and_audience(conn: sqlite3.Connection, r):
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
        if tokens & FILM_KEYWORDS:
            preferred.append(d)

    host = r.choice(preferred if preferred else everyone)
    audience = [x for x in everyone if x["id"] != host["id"]]
    r.shuffle(audience)
    return host, audience[: r.randint(3, 9)]


def daily_cinema(conn: sqlite3.Connection, day: int, seed: str, force: bool = False) -> dict[str, Any]:
    """Potentially host a classic film screening or outdoor movie night."""
    ensure_cinema_schema(conn)
    existing = conn.execute(
        "SELECT id FROM film_screenings WHERE day = ? LIMIT 1", (day,)
    ).fetchone()
    if existing and not force:
        return {"screened": False, "reason": "already_screened"}

    r = rng_for(seed, f"cinema:{day}")
    if not force:
        last = conn.execute("SELECT MAX(day) AS d FROM film_screenings").fetchone()
        last_day = int(last["d"]) if last and last["d"] is not None else -MAX_CADENCE_DAYS
        gap = day - last_day
        if gap < MIN_CADENCE_DAYS:
            return {"screened": False, "reason": "cooldown"}
        if gap < MAX_CADENCE_DAYS and r.random() > P_SCHEDULE_IN_WINDOW:
            return {"screened": False, "reason": "skipped"}

    host, audience = _pick_host_and_audience(conn, r)
    if not host:
        return {"screened": False, "reason": "no_host"}

    year = date_of(day)[0]
    season = season_of(day)
    cond = _weather_condition(conn, day)
    outdoor = (season in ("spring", "summer", "autumn") and cond in OUTDOOR_WEATHER)
    mode = "outdoor_lawn" if outdoor else "indoor_theater"
    place_id, place_name = _pick_venue(conn, outdoor)
    title, genre, release_year = r.choice(FILM_CATALOG)

    tickets_cents = 0
    for v in audience:
        conn.execute(
            "UPDATE agent_state SET fun = MIN(100, fun + 6), social = MIN(100, social + 3), "
            "stress = MAX(0, stress - 3) WHERE agent_id = ?",
            (v["id"],),
        )
        if v["money_cents"] >= MIN_WALLET_CENTS and r.random() < 0.7:
            conn.execute(
                "UPDATE agent_state SET money_cents = money_cents - ? WHERE agent_id = ?",
                (TICKET_CENTS, v["id"]),
            )
            conn.execute(
                "UPDATE town_account SET balance_cents = balance_cents + ? WHERE id = 1",
                (TICKET_CENTS,),
            )
            tickets_cents += TICKET_CENTS

    conn.execute(
        "UPDATE agent_state SET fun = MIN(100, fun + 5), social = MIN(100, social + 3) "
        "WHERE agent_id = ?",
        (host["id"],),
    )

    attendees_count = len(audience) + 1
    where_note = "under the stars at" if outdoor else "indoors at"
    summary = (
        f"{host['name']} screened \"{title}\" ({release_year}) {where_note} {place_name} "
        f"for {attendees_count} neighbors (${tickets_cents / 100:.2f} concessions)."
    )

    conn.execute(
        """INSERT INTO film_screenings
           (day, year, season, title, genre, release_year, mode, weather_condition,
            host_agent_id, place_id, attendees_count, tickets_cents, summary)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            day, year, season, title, genre, release_year, mode, cond,
            host["id"], place_id, attendees_count, tickets_cents, summary,
        ),
    )

    emit(
        conn,
        day * TICKS_PER_DAY,
        "film_screening",
        place_id=place_id,
        a=host["id"],
        importance=MAJOR if attendees_count >= 7 else NOTABLE,
        title=title,
        genre=genre,
        mode=mode,
        attendees_count=attendees_count,
        tickets_cents=tickets_cents,
        summary=summary,
    )

    return {
        "screened": True,
        "title": title,
        "mode": mode,
        "attendees_count": attendees_count,
        "tickets_cents": tickets_cents,
        "summary": summary,
    }


def list_screenings(conn: sqlite3.Connection, limit: int = 20) -> list[dict[str, Any]]:
    ensure_cinema_schema(conn)
    rows = conn.execute(
        """SELECT f.*, a.name AS host_name, p.name AS place_name
           FROM film_screenings f
           LEFT JOIN agents a ON a.id = f.host_agent_id
           LEFT JOIN places p ON p.id = f.place_id
           ORDER BY f.day DESC, f.id DESC
           LIMIT ?""",
        (limit,),
    ).fetchall()
    return [dict(r) for r in rows]


def cinema_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    ensure_cinema_schema(conn)
    stats = conn.execute(
        """SELECT COUNT(*) AS total_screenings,
                  COALESCE(SUM(CASE WHEN mode = 'outdoor_lawn' THEN 1 ELSE 0 END), 0) AS outdoor_count,
                  COALESCE(SUM(attendees_count), 0) AS total_attendees,
                  COALESCE(SUM(tickets_cents), 0) AS total_tickets_cents
           FROM film_screenings"""
    ).fetchone()
    return {
        "total_screenings": int(stats["total_screenings"]) if stats else 0,
        "outdoor_count": int(stats["outdoor_count"]) if stats else 0,
        "total_attendees": int(stats["total_attendees"]) if stats else 0,
        "total_tickets_cents": int(stats["total_tickets_cents"]) if stats else 0,
        "screenings": list_screenings(conn, limit=20),
    }
