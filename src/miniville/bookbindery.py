"""Hand-Bound Bookbindery & Town Zine Press (v0.91).

Every 10-15 days, local writers, illustrators, and readers gather to stitch
chapbooks, recipe zines, and seasonal village almanacs. Neighbors buy copies
directly from the binder (``buyer -> binder``, $6 per copy, 100% conserved)
with a small fun and social lift.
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
MAX_CADENCE_DAYS = 15
P_SCHEDULE_IN_WINDOW = 0.4

COPY_PRICE_CENTS = 600
MIN_BUYER_WALLET_CENTS = 2_500

EDITIONS: tuple[str, ...] = (
    "Winter Recipe Zine",
    "Meadow Field Sketches",
    "River Folklore Chapbook",
    "Downtown History Almanac",
    "Quiet Mornings Poetry",
    "Town Garden Notes",
)

BINDERY_KEYWORDS = frozenset({
    "reading", "writing", "books", "poetry", "printing",
    "art", "drawing", "sketching", "history", "journalism", "crafts",
})


def ensure_bookbindery_schema(conn: sqlite3.Connection) -> None:
    """Create the `bookbindery_editions` table and index if absent."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS bookbindery_editions (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            day             INTEGER NOT NULL,
            year            INTEGER NOT NULL,
            season          TEXT NOT NULL,
            edition_title   TEXT NOT NULL,
            binder_agent_id INTEGER REFERENCES agents(id),
            place_id        INTEGER REFERENCES places(id),
            copies_sold     INTEGER NOT NULL DEFAULT 0,
            revenue_cents   INTEGER NOT NULL DEFAULT 0,
            summary         TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_bookbindery_editions_day ON bookbindery_editions(day DESC)"
    )


def _pick_place(conn: sqlite3.Connection) -> tuple[int | None, str]:
    for nm in ("Town Library", "Miniville Community Center", "Riverside Diner"):
        row = conn.execute("SELECT id, name FROM places WHERE name = ? LIMIT 1", (nm,)).fetchone()
        if row:
            return int(row["id"]), str(row["name"])
    row = conn.execute(
        "SELECT id, name FROM places WHERE kind IN ('public', 'civic', 'culture', 'leisure') ORDER BY id ASC LIMIT 1"
    ).fetchone()
    return (int(row["id"]), str(row["name"])) if row else (None, "Town Pressroom")


def daily_bookbindery(conn: sqlite3.Connection, day: int, seed: str, force: bool = False) -> dict[str, Any]:
    """Potentially run a Hand-Bound Bookbindery & Town Zine Press session."""
    ensure_bookbindery_schema(conn)
    if conn.execute("SELECT id FROM bookbindery_editions WHERE day = ? LIMIT 1", (day,)).fetchone() and not force:
        return {"held": False, "reason": "already_held"}
    r = rng_for(seed, f"bookbindery:{day}")
    if not force:
        last = conn.execute("SELECT MAX(day) AS d FROM bookbindery_editions").fetchone()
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
        if tokens & BINDERY_KEYWORDS:
            preferred.append(d)

    binder = r.choice(preferred if preferred else everyone)
    readers = [x for x in everyone if x["id"] != binder["id"]]
    r.shuffle(readers)
    readers = readers[: r.randint(min(2, len(readers)), min(7, len(readers)))]

    year, season = date_of(day)[0], season_of(day)
    edition_title = r.choice(EDITIONS)
    place_id, place_name = _pick_place(conn)

    copies_sold = 0
    revenue_cents = 0
    for rd in readers:
        conn.execute(
            "UPDATE agent_state SET fun = MIN(100, fun + 4), social = MIN(100, social + 3), "
            "stress = MAX(0, stress - 2) WHERE agent_id = ?",
            (rd["id"],),
        )
        if rd["money_cents"] >= MIN_BUYER_WALLET_CENTS and r.random() < 0.7:
            conn.execute(
                "UPDATE agent_state SET money_cents = money_cents - ? WHERE agent_id = ?",
                (COPY_PRICE_CENTS, rd["id"]),
            )
            conn.execute(
                "UPDATE agent_state SET money_cents = money_cents + ? WHERE agent_id = ?",
                (COPY_PRICE_CENTS, binder["id"]),
            )
            copies_sold += 1
            revenue_cents += COPY_PRICE_CENTS

    conn.execute(
        "UPDATE agent_state SET fun = MIN(100, fun + 5), stress = MAX(0, stress - 2) WHERE agent_id = ?",
        (binder["id"],),
    )

    summary = (
        f"{binder['name']} bound '{edition_title}' at {place_name}, "
        f"selling {copies_sold} copies (${revenue_cents / 100:.2f})."
    )
    conn.execute(
        """INSERT INTO bookbindery_editions
           (day, year, season, edition_title, binder_agent_id, place_id,
            copies_sold, revenue_cents, summary)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (day, year, season, edition_title, binder["id"], place_id, copies_sold, revenue_cents, summary),
    )
    emit(
        conn, day * TICKS_PER_DAY, "bookbindery_edition",
        place_id=place_id, a=binder["id"],
        importance=MAJOR if copies_sold >= 5 else NOTABLE,
        edition_title=edition_title, copies_sold=copies_sold,
        revenue_cents=revenue_cents, summary=summary,
    )
    return {
        "held": True,
        "edition_title": edition_title,
        "copies_sold": copies_sold,
        "revenue_cents": revenue_cents,
        "summary": summary,
    }


def list_editions(conn: sqlite3.Connection, limit: int = 20) -> list[dict[str, Any]]:
    ensure_bookbindery_schema(conn)
    rows = conn.execute(
        """SELECT b.*, a.name AS binder_name, p.name AS place_name
           FROM bookbindery_editions b
           LEFT JOIN agents a ON a.id = b.binder_agent_id
           LEFT JOIN places p ON p.id = b.place_id
           ORDER BY b.day DESC, b.id DESC LIMIT ?""",
        (limit,),
    ).fetchall()
    return [dict(row) for row in rows]


def bookbindery_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    ensure_bookbindery_schema(conn)
    stats = conn.execute(
        """SELECT COUNT(*) AS total_editions,
                  COALESCE(SUM(copies_sold), 0) AS total_copies_sold,
                  COALESCE(SUM(revenue_cents), 0) AS total_revenue_cents
           FROM bookbindery_editions"""
    ).fetchone()
    return {
        "total_editions": int(stats["total_editions"]) if stats else 0,
        "total_copies_sold": int(stats["total_copies_sold"]) if stats else 0,
        "total_revenue_cents": int(stats["total_revenue_cents"]) if stats else 0,
        "editions": list_editions(conn, limit=20),
    }
