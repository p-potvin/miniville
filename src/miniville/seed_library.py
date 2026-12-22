"""Heirloom Seed Library & Garden Swap (v0.93).

Every 11-17 days, gardeners gather at Town Library or Lush Meadow Park to
exchange heirloom vegetable seeds, native wildflower mixes, and starter bulbs.
Neighbors reimburse packet envelopes directly to the volunteer curator
(``gardener -> curator``, $3 per packet, 100% conserved) with mild fun,
social, and stress benefits.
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
MAX_CADENCE_DAYS = 17
P_SCHEDULE_IN_WINDOW = 0.38

PACKET_FEE_CENTS = 300
MIN_GARDENER_WALLET_CENTS = 2_500

COLLECTIONS: tuple[str, ...] = (
    "Heirloom Tomato & Basil",
    "Native Pollinator Mix",
    "Heritage Squash & Beans",
    "Cold-Hardy Greens",
    "Cottage Herb & Lavender",
    "Sunflower & Zinnia Bundle",
)

SEED_KEYWORDS = frozenset({
    "gardening", "botany", "flowers", "herbs", "farming",
    "homesteading", "composting", "nature", "outdoors", "plants",
})


def ensure_seed_library_schema(conn: sqlite3.Connection) -> None:
    """Create the `seed_swaps` table and index if absent."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS seed_swaps (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            day              INTEGER NOT NULL,
            year             INTEGER NOT NULL,
            season           TEXT NOT NULL,
            collection_name  TEXT NOT NULL,
            curator_agent_id INTEGER REFERENCES agents(id),
            place_id         INTEGER REFERENCES places(id),
            packets_shared   INTEGER NOT NULL DEFAULT 0,
            fees_cents       INTEGER NOT NULL DEFAULT 0,
            summary          TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_seed_swaps_day ON seed_swaps(day DESC)"
    )


def _pick_place(conn: sqlite3.Connection) -> tuple[int | None, str]:
    for nm in ("Town Library", "Lush Meadow Park", "Miniville Community Center"):
        row = conn.execute("SELECT id, name FROM places WHERE name = ? LIMIT 1", (nm,)).fetchone()
        if row:
            return int(row["id"]), str(row["name"])
    row = conn.execute(
        "SELECT id, name FROM places WHERE kind IN ('public', 'civic', 'leisure') ORDER BY id ASC LIMIT 1"
    ).fetchone()
    return (int(row["id"]), str(row["name"])) if row else (None, "Seed Exchange Table")


def daily_seed_library(conn: sqlite3.Connection, day: int, seed: str, force: bool = False) -> dict[str, Any]:
    """Potentially host an Heirloom Seed Library & Garden Swap."""
    ensure_seed_library_schema(conn)
    if conn.execute("SELECT id FROM seed_swaps WHERE day = ? LIMIT 1", (day,)).fetchone() and not force:
        return {"held": False, "reason": "already_held"}
    r = rng_for(seed, f"seed_library:{day}")
    if not force:
        last = conn.execute("SELECT MAX(day) AS d FROM seed_swaps").fetchone()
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
        if tokens & SEED_KEYWORDS:
            preferred.append(d)

    curator = r.choice(preferred if preferred else everyone)
    gardeners = [x for x in everyone if x["id"] != curator["id"]]
    r.shuffle(gardeners)
    gardeners = gardeners[: r.randint(min(2, len(gardeners)), min(7, len(gardeners)))]

    year, season = date_of(day)[0], season_of(day)
    collection_name = r.choice(COLLECTIONS)
    place_id, place_name = _pick_place(conn)

    packets_shared = 0
    fees_cents = 0
    for gd in gardeners:
        packets_shared += 1
        conn.execute(
            "UPDATE agent_state SET fun = MIN(100, fun + 4), social = MIN(100, social + 3), "
            "stress = MAX(0, stress - 3) WHERE agent_id = ?",
            (gd["id"],),
        )
        if gd["money_cents"] >= MIN_GARDENER_WALLET_CENTS and r.random() < 0.7:
            conn.execute(
                "UPDATE agent_state SET money_cents = money_cents - ? WHERE agent_id = ?",
                (PACKET_FEE_CENTS, gd["id"]),
            )
            conn.execute(
                "UPDATE agent_state SET money_cents = money_cents + ? WHERE agent_id = ?",
                (PACKET_FEE_CENTS, curator["id"]),
            )
            fees_cents += PACKET_FEE_CENTS

    conn.execute(
        "UPDATE agent_state SET fun = MIN(100, fun + 5), stress = MAX(0, stress - 2) WHERE agent_id = ?",
        (curator["id"],),
    )

    summary = (
        f"{curator['name']} ran the Seed Library swap ({collection_name}) at {place_name}, "
        f"sharing {packets_shared} packets (${fees_cents / 100:.2f} packet fees)."
    )
    conn.execute(
        """INSERT INTO seed_swaps
           (day, year, season, collection_name, curator_agent_id, place_id,
            packets_shared, fees_cents, summary)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (day, year, season, collection_name, curator["id"], place_id, packets_shared, fees_cents, summary),
    )
    emit(
        conn, day * TICKS_PER_DAY, "seed_library_swap",
        place_id=place_id, a=curator["id"],
        importance=MAJOR if packets_shared >= 6 else NOTABLE,
        collection_name=collection_name, packets_shared=packets_shared,
        fees_cents=fees_cents, summary=summary,
    )
    return {
        "held": True,
        "collection_name": collection_name,
        "packets_shared": packets_shared,
        "fees_cents": fees_cents,
        "summary": summary,
    }


def list_swaps(conn: sqlite3.Connection, limit: int = 20) -> list[dict[str, Any]]:
    ensure_seed_library_schema(conn)
    rows = conn.execute(
        """SELECT s.*, a.name AS curator_name, p.name AS place_name
           FROM seed_swaps s
           LEFT JOIN agents a ON a.id = s.curator_agent_id
           LEFT JOIN places p ON p.id = s.place_id
           ORDER BY s.day DESC, s.id DESC LIMIT ?""",
        (limit,),
    ).fetchall()
    return [dict(row) for row in rows]


def seed_library_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    ensure_seed_library_schema(conn)
    stats = conn.execute(
        """SELECT COUNT(*) AS total_swaps,
                  COALESCE(SUM(packets_shared), 0) AS total_packets_shared,
                  COALESCE(SUM(fees_cents), 0) AS total_fees_cents
           FROM seed_swaps"""
    ).fetchone()
    return {
        "total_swaps": int(stats["total_swaps"]) if stats else 0,
        "total_packets_shared": int(stats["total_packets_shared"]) if stats else 0,
        "total_fees_cents": int(stats["total_fees_cents"]) if stats else 0,
        "swaps": list_swaps(conn, limit=20),
    }
