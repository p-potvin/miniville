"""Vinyl Record Swap & Listening Lounge (v0.96).

Every 10-16 days, music fans and collectors spin classic LPs and swap crates
at Grand Theater, Riverside Diner, or Miniville Community Center. Neighbors
purchase records directly from the seller (``buyer -> seller``, $8 per LP,
100% conserved) while boosting fun, social, and stress relief.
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
P_SCHEDULE_IN_WINDOW = 0.4

LP_PRICE_CENTS = 800
MIN_BUYER_WALLET_CENTS = 2_500

GENRES: tuple[str, ...] = (
    "70s Soul & Funk",
    "Classic Blue Note Jazz",
    "Indie Folk Pressings",
    "Motown Greatest Hits",
    "Ambient Synth & Lo-Fi",
    "Folk Rock Rarities",
)

VINYL_KEYWORDS = frozenset({
    "music", "vinyl", "jazz", "records", "rock",
    "audio", "collecting", "singing", "piano", "guitar", "dancing",
})


def ensure_vinyl_swap_schema(conn: sqlite3.Connection) -> None:
    """Create the `vinyl_swaps` table and index if absent."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS vinyl_swaps (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            day             INTEGER NOT NULL,
            year            INTEGER NOT NULL,
            season          TEXT NOT NULL,
            genre           TEXT NOT NULL,
            seller_agent_id INTEGER REFERENCES agents(id),
            place_id        INTEGER REFERENCES places(id),
            records_sold    INTEGER NOT NULL DEFAULT 0,
            revenue_cents   INTEGER NOT NULL DEFAULT 0,
            summary         TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_vinyl_swaps_day ON vinyl_swaps(day DESC)"
    )


def _pick_place(conn: sqlite3.Connection) -> tuple[int | None, str]:
    for nm in ("Grand Theater", "Riverside Diner", "Miniville Community Center"):
        row = conn.execute("SELECT id, name FROM places WHERE name = ? LIMIT 1", (nm,)).fetchone()
        if row:
            return int(row["id"]), str(row["name"])
    row = conn.execute(
        "SELECT id, name FROM places WHERE kind IN ('leisure', 'public', 'civic') ORDER BY id ASC LIMIT 1"
    ).fetchone()
    return (int(row["id"]), str(row["name"])) if row else (None, "Listening Lounge")


def daily_vinyl_swap(conn: sqlite3.Connection, day: int, seed: str, force: bool = False) -> dict[str, Any]:
    """Potentially host a Vinyl Record Swap & Listening Lounge."""
    ensure_vinyl_swap_schema(conn)
    if conn.execute("SELECT id FROM vinyl_swaps WHERE day = ? LIMIT 1", (day,)).fetchone() and not force:
        return {"held": False, "reason": "already_held"}
    r = rng_for(seed, f"vinyl_swap:{day}")
    if not force:
        last = conn.execute("SELECT MAX(day) AS d FROM vinyl_swaps").fetchone()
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
        if tokens & VINYL_KEYWORDS:
            preferred.append(d)

    seller = r.choice(preferred if preferred else everyone)
    buyers = [x for x in everyone if x["id"] != seller["id"]]
    r.shuffle(buyers)
    buyers = buyers[: r.randint(min(2, len(buyers)), min(7, len(buyers)))]

    year, season = date_of(day)[0], season_of(day)
    genre = r.choice(GENRES)
    place_id, place_name = _pick_place(conn)

    records_sold = 0
    revenue_cents = 0
    for by in buyers:
        conn.execute(
            "UPDATE agent_state SET fun = MIN(100, fun + 5), social = MIN(100, social + 4), "
            "stress = MAX(0, stress - 3) WHERE agent_id = ?",
            (by["id"],),
        )
        if by["money_cents"] >= MIN_BUYER_WALLET_CENTS and r.random() < 0.7:
            conn.execute(
                "UPDATE agent_state SET money_cents = money_cents - ? WHERE agent_id = ?",
                (LP_PRICE_CENTS, by["id"]),
            )
            conn.execute(
                "UPDATE agent_state SET money_cents = money_cents + ? WHERE agent_id = ?",
                (LP_PRICE_CENTS, seller["id"]),
            )
            records_sold += 1
            revenue_cents += LP_PRICE_CENTS

    conn.execute(
        "UPDATE agent_state SET fun = MIN(100, fun + 5), stress = MAX(0, stress - 2) WHERE agent_id = ?",
        (seller["id"],),
    )

    summary = (
        f"{seller['name']} spun {genre} at the Vinyl Swap ({place_name}), "
        f"selling {records_sold} LPs (${revenue_cents / 100:.2f})."
    )
    conn.execute(
        """INSERT INTO vinyl_swaps
           (day, year, season, genre, seller_agent_id, place_id,
            records_sold, revenue_cents, summary)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (day, year, season, genre, seller["id"], place_id, records_sold, revenue_cents, summary),
    )
    emit(
        conn, day * TICKS_PER_DAY, "vinyl_swap",
        place_id=place_id, a=seller["id"],
        importance=MAJOR if records_sold >= 5 else NOTABLE,
        genre=genre, records_sold=records_sold,
        revenue_cents=revenue_cents, summary=summary,
    )
    return {
        "held": True,
        "genre": genre,
        "records_sold": records_sold,
        "revenue_cents": revenue_cents,
        "summary": summary,
    }


def list_swaps(conn: sqlite3.Connection, limit: int = 20) -> list[dict[str, Any]]:
    ensure_vinyl_swap_schema(conn)
    rows = conn.execute(
        """SELECT v.*, a.name AS seller_name, p.name AS place_name
           FROM vinyl_swaps v
           LEFT JOIN agents a ON a.id = v.seller_agent_id
           LEFT JOIN places p ON p.id = v.place_id
           ORDER BY v.day DESC, v.id DESC LIMIT ?""",
        (limit,),
    ).fetchall()
    return [dict(row) for row in rows]


def vinyl_swap_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    ensure_vinyl_swap_schema(conn)
    stats = conn.execute(
        """SELECT COUNT(*) AS total_swaps,
                  COALESCE(SUM(records_sold), 0) AS total_records_sold,
                  COALESCE(SUM(revenue_cents), 0) AS total_revenue_cents
           FROM vinyl_swaps"""
    ).fetchone()
    return {
        "total_swaps": int(stats["total_swaps"]) if stats else 0,
        "total_records_sold": int(stats["total_records_sold"]) if stats else 0,
        "total_revenue_cents": int(stats["total_revenue_cents"]) if stats else 0,
        "swaps": list_swaps(conn, limit=20),
    }
