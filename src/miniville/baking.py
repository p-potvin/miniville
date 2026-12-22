"""Sourdough Bakery Co-op & Bread Exchange (v0.87).

Every 9-14 days, home bakers gather at Riverside Diner or Miniville Community
Center for a fresh loaf swap and sourdough bake. Neighbors purchase warm
loaves directly from the baker (``buyer -> baker``, $7 per loaf, 100%
conserved) with real hunger and morale relief.
"""
from __future__ import annotations

import json
import sqlite3
from typing import Any

from .events import MAJOR, NOTABLE, emit
from .rng import rng_for
from .seasons import date_of, season_of
from .timekeeper import TICKS_PER_DAY

MIN_CADENCE_DAYS = 9
MAX_CADENCE_DAYS = 14
P_SCHEDULE_IN_WINDOW = 0.4

LOAF_PRICE_CENTS = 700
MIN_BUYER_WALLET_CENTS = 2_500

LOAVES: tuple[str, ...] = (
    "Country Levain",
    "Seeded Dark Rye",
    "Rosemary Focaccia",
    "Honey Oat Boule",
    "Walnut Sourdough",
    "Cinnamon Cardamom Rolls",
)

BAKING_KEYWORDS = frozenset({
    "baking", "cooking", "bread", "pastry", "food",
    "hospitality", "homesteading", "recipes", "coffee",
})


def ensure_baking_schema(conn: sqlite3.Connection) -> None:
    """Create the `bakery_swaps` table and index if absent."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS bakery_swaps (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            day            INTEGER NOT NULL,
            year           INTEGER NOT NULL,
            season         TEXT NOT NULL,
            loaf_kind      TEXT NOT NULL,
            baker_agent_id INTEGER REFERENCES agents(id),
            place_id       INTEGER REFERENCES places(id),
            loaves_sold    INTEGER NOT NULL DEFAULT 0,
            revenue_cents  INTEGER NOT NULL DEFAULT 0,
            summary        TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_bakery_swaps_day ON bakery_swaps(day DESC)"
    )


def _pick_place(conn: sqlite3.Connection) -> tuple[int | None, str]:
    for nm in ("The Scenic Bean", "Riverside Diner", "Miniville Community Center"):
        row = conn.execute(
            "SELECT id, name FROM places WHERE name = ? LIMIT 1", (nm,)
        ).fetchone()
        if row:
            return int(row["id"]), str(row["name"])
    row = conn.execute(
        "SELECT id, name FROM places WHERE kind IN ('food', 'civic', 'public') ORDER BY id ASC LIMIT 1"
    ).fetchone()
    if row:
        return int(row["id"]), str(row["name"])
    return None, "Bakery Co-op"


def _pick_baker_and_buyers(conn: sqlite3.Connection, r):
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
            if isinstance(items, dict):
                items = list(items.keys()) + list(items.values())
            for it in items:
                tokens.update(w.strip(",.").lower() for w in str(it).split())
        if tokens & BAKING_KEYWORDS:
            preferred.append(d)
    baker = r.choice(preferred if preferred else everyone)
    buyers = [x for x in everyone if x["id"] != baker["id"] and x["money_cents"] >= MIN_BUYER_WALLET_CENTS]
    r.shuffle(buyers)
    return baker, buyers[: r.randint(2, 6)]


def daily_baking(conn: sqlite3.Connection, day: int, seed: str, force: bool = False) -> dict[str, Any]:
    """Potentially run a sourdough bread exchange."""
    ensure_baking_schema(conn)
    if conn.execute("SELECT id FROM bakery_swaps WHERE day = ? LIMIT 1", (day,)).fetchone() and not force:
        return {"held": False, "reason": "already_held"}
    r = rng_for(seed, f"baking:{day}")
    if not force:
        last = conn.execute("SELECT MAX(day) AS d FROM bakery_swaps").fetchone()
        gap = day - (int(last["d"]) if last and last["d"] is not None else -MAX_CADENCE_DAYS)
        if gap < MIN_CADENCE_DAYS:
            return {"held": False, "reason": "cooldown"}
        if gap < MAX_CADENCE_DAYS and r.random() > P_SCHEDULE_IN_WINDOW:
            return {"held": False, "reason": "skipped"}

    baker, buyers = _pick_baker_and_buyers(conn, r)
    if not baker:
        return {"held": False, "reason": "no_baker"}
    year, season = date_of(day)[0], season_of(day)
    loaf_kind = r.choice(LOAVES)
    place_id, place_name = _pick_place(conn)

    loaves_sold = 0
    revenue_cents = 0
    for b in buyers:
        conn.execute(
            "UPDATE agent_state SET money_cents = money_cents - ?, hunger = MAX(0, hunger - 12), "
            "fun = MIN(100, fun + 4) WHERE agent_id = ?",
            (LOAF_PRICE_CENTS, b["id"]),
        )
        conn.execute(
            "UPDATE agent_state SET money_cents = money_cents + ? WHERE agent_id = ?",
            (LOAF_PRICE_CENTS, baker["id"]),
        )
        loaves_sold += 1
        revenue_cents += LOAF_PRICE_CENTS
    conn.execute(
        "UPDATE agent_state SET fun = MIN(100, fun + 5), social = MIN(100, social + 3) WHERE agent_id = ?",
        (baker["id"],),
    )

    summary = (
        f"{baker['name']} baked fresh {loaf_kind} at {place_name}, swapping "
        f"{loaves_sold} loaves for ${revenue_cents / 100:.2f}."
    )
    conn.execute(
        """INSERT INTO bakery_swaps
           (day, year, season, loaf_kind, baker_agent_id, place_id, loaves_sold, revenue_cents, summary)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (day, year, season, loaf_kind, baker["id"], place_id, loaves_sold, revenue_cents, summary),
    )
    emit(
        conn, day * TICKS_PER_DAY, "bakery_swap",
        place_id=place_id, a=baker["id"],
        importance=MAJOR if loaves_sold >= 5 else NOTABLE,
        loaf_kind=loaf_kind, loaves_sold=loaves_sold, revenue_cents=revenue_cents, summary=summary,
    )
    return {"held": True, "loaf_kind": loaf_kind, "loaves_sold": loaves_sold, "revenue_cents": revenue_cents, "summary": summary}


def list_swaps(conn: sqlite3.Connection, limit: int = 20) -> list[dict[str, Any]]:
    ensure_baking_schema(conn)
    rows = conn.execute(
        """SELECT b.*, a.name AS baker_name, p.name AS place_name
           FROM bakery_swaps b
           LEFT JOIN agents a ON a.id = b.baker_agent_id
           LEFT JOIN places p ON p.id = b.place_id
           ORDER BY b.day DESC, b.id DESC LIMIT ?""",
        (limit,),
    ).fetchall()
    return [dict(r) for r in rows]


def baking_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    ensure_baking_schema(conn)
    stats = conn.execute(
        """SELECT COUNT(*) AS total_swaps,
                  COALESCE(SUM(loaves_sold), 0) AS total_loaves_sold,
                  COALESCE(SUM(revenue_cents), 0) AS total_revenue_cents
           FROM bakery_swaps"""
    ).fetchone()
    return {
        "total_swaps": int(stats["total_swaps"]) if stats else 0,
        "total_loaves_sold": int(stats["total_loaves_sold"]) if stats else 0,
        "total_revenue_cents": int(stats["total_revenue_cents"]) if stats else 0,
        "swaps": list_swaps(conn, limit=20),
    }
