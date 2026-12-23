"""Town Trivia Night & Pub Quiz League (v0.99).

Every 8-13 days, neighbors gather at Riverside Diner or Miniville Community
Center for a brisk pub quiz across local history, science, music, and cinema.
Conserved $3 entry fees pool strictly from participants and pay out to the
winning quizzer (``player -> winner``, 100% conserved) while giving everyone
fun, social, and stress relief.
"""
from __future__ import annotations

import json
import sqlite3
from typing import Any

from .events import MAJOR, NOTABLE, emit
from .rng import rng_for
from .seasons import date_of, season_of
from .timekeeper import TICKS_PER_DAY

MIN_CADENCE_DAYS = 8
MAX_CADENCE_DAYS = 13
P_SCHEDULE_IN_WINDOW = 0.42

BUY_IN_CENTS = 300
MIN_BUY_IN_WALLET_CENTS = 2_000

CATEGORIES: tuple[str, ...] = (
    "Regional History & Maps",
    "Classic Cinema & TV",
    "Music Through the Decades",
    "Nature & Astronomy",
    "Food & World Culture",
    "General Oddities",
)

TRIVIA_KEYWORDS = frozenset({
    "trivia", "reading", "history", "quiz", "puzzles",
    "chess", "games", "movies", "music", "science",
})


def ensure_trivia_night_schema(conn: sqlite3.Connection) -> None:
    """Create the `trivia_nights` table and index if absent."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS trivia_nights (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            day             INTEGER NOT NULL,
            year            INTEGER NOT NULL,
            season          TEXT NOT NULL,
            category        TEXT NOT NULL,
            winner_agent_id INTEGER REFERENCES agents(id),
            place_id        INTEGER REFERENCES places(id),
            player_count    INTEGER NOT NULL DEFAULT 0,
            pot_cents       INTEGER NOT NULL DEFAULT 0,
            summary         TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_trivia_nights_day ON trivia_nights(day DESC)"
    )


def _pick_place(conn: sqlite3.Connection) -> tuple[int | None, str]:
    for nm in ("Riverside Diner", "Miniville Community Center", "Grand Theater"):
        row = conn.execute("SELECT id, name FROM places WHERE name = ? LIMIT 1", (nm,)).fetchone()
        if row:
            return int(row["id"]), str(row["name"])
    row = conn.execute(
        "SELECT id, name FROM places WHERE kind IN ('public', 'leisure', 'civic') ORDER BY id ASC LIMIT 1"
    ).fetchone()
    return (int(row["id"]), str(row["name"])) if row else (None, "Quiz Hall")


def daily_trivia_night(conn: sqlite3.Connection, day: int, seed: str, force: bool = False) -> dict[str, Any]:
    """Potentially host a Town Trivia Night & Pub Quiz League match."""
    ensure_trivia_night_schema(conn)
    if conn.execute("SELECT id FROM trivia_nights WHERE day = ? LIMIT 1", (day,)).fetchone() and not force:
        return {"held": False, "reason": "already_held"}
    r = rng_for(seed, f"trivia_night:{day}")
    if not force:
        last = conn.execute("SELECT MAX(day) AS d FROM trivia_nights").fetchone()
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

    players = [
        {"id": int(row["id"]), "name": str(row["name"]), "money_cents": int(row["money_cents"])}
        for row in rows
    ]
    r.shuffle(players)
    players = players[: r.randint(min(2, len(players)), min(8, len(players)))]

    # Slight edge to agents with trivia/reading/history hobbies
    preferred_ids: set[int] = set()
    by_id = {int(row["id"]): row for row in rows}
    for pl in players:
        row = by_id[pl["id"]]
        tokens: set[str] = set()
        for raw in (row["hobbies_json"], row["skills_json"]):
            try:
                items = json.loads(raw or "[]")
            except (TypeError, ValueError):
                items = []
            for it in (items if isinstance(items, list) else []):
                tokens.update(w.strip(",.").lower() for w in str(it).split())
        if tokens & TRIVIA_KEYWORDS:
            preferred_ids.add(pl["id"])

    pool = [pl for pl in players if pl["id"] in preferred_ids] or players
    winner = r.choice(pool)

    year, season = date_of(day)[0], season_of(day)
    category = r.choice(CATEGORIES)
    place_id, place_name = _pick_place(conn)

    pot_cents = 0
    for pl in players:
        conn.execute(
            "UPDATE agent_state SET fun = MIN(100, fun + 6), social = MIN(100, social + 5), "
            "stress = MAX(0, stress - 3) WHERE agent_id = ?",
            (pl["id"],),
        )
        if pl["id"] != winner["id"] and pl["money_cents"] >= MIN_BUY_IN_WALLET_CENTS:
            conn.execute(
                "UPDATE agent_state SET money_cents = money_cents - ? WHERE agent_id = ?",
                (BUY_IN_CENTS, pl["id"]),
            )
            conn.execute(
                "UPDATE agent_state SET money_cents = money_cents + ? WHERE agent_id = ?",
                (BUY_IN_CENTS, winner["id"]),
            )
            pot_cents += BUY_IN_CENTS

    player_count = len(players)
    summary = (
        f"{winner['name']} won {category} Trivia Night at {place_name} "
        f"against {player_count - 1} neighbors (${pot_cents / 100:.2f} pot)."
    )
    conn.execute(
        """INSERT INTO trivia_nights
           (day, year, season, category, winner_agent_id, place_id,
            player_count, pot_cents, summary)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (day, year, season, category, winner["id"], place_id, player_count, pot_cents, summary),
    )
    emit(
        conn, day * TICKS_PER_DAY, "trivia_night",
        place_id=place_id, a=winner["id"],
        importance=MAJOR if player_count >= 7 else NOTABLE,
        category=category, player_count=player_count, pot_cents=pot_cents, summary=summary,
    )
    return {
        "held": True,
        "category": category,
        "winner": winner["name"],
        "player_count": player_count,
        "pot_cents": pot_cents,
        "summary": summary,
    }


def list_nights(conn: sqlite3.Connection, limit: int = 20) -> list[dict[str, Any]]:
    ensure_trivia_night_schema(conn)
    rows = conn.execute(
        """SELECT t.*, a.name AS winner_name, p.name AS place_name
           FROM trivia_nights t
           LEFT JOIN agents a ON a.id = t.winner_agent_id
           LEFT JOIN places p ON p.id = t.place_id
           ORDER BY t.day DESC, t.id DESC LIMIT ?""",
        (limit,),
    ).fetchall()
    return [dict(row) for row in rows]


def trivia_night_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    ensure_trivia_night_schema(conn)
    stats = conn.execute(
        """SELECT COUNT(*) AS total_nights,
                  COALESCE(SUM(player_count), 0) AS total_players,
                  COALESCE(SUM(pot_cents), 0) AS total_pot_cents
           FROM trivia_nights"""
    ).fetchone()
    return {
        "total_nights": int(stats["total_nights"]) if stats else 0,
        "total_players": int(stats["total_players"]) if stats else 0,
        "total_pot_cents": int(stats["total_pot_cents"]) if stats else 0,
        "nights": list_nights(conn, limit=20),
    }
