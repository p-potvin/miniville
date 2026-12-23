"""Cider Press, Pickling & Fermentation Cellar (v0.81).

Every 12-18 days, homesteaders and cooks press seasonal cider, crock kimchi
or sauerkraut, share sourdough starters, or jar berry preserves. Batches sell
directly wallet-to-wallet from neighbors to the maker (``buyer -> maker``,
$8 per jar/bottle, 100% conserved).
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
P_SCHEDULE_IN_WINDOW = 0.35

BOTTLE_PRICE_CENTS = 800
MIN_BUYER_WALLET_CENTS = 3_000

SEASONAL_BATCHES: dict[str, tuple[tuple[str, str], ...]] = {
    "spring": (("Rhubarb Shrub", "shrub"), ("Pickled Ramp Bulbs", "pickle"), ("Dandelion Root Beer", "brew")),
    "summer": (("Wild Blackberry Jam", "preserve"), ("Dill Cucumber Crocks", "pickle"), ("Elderflower Cordial", "brew")),
    "autumn": (("Spiced Orchard Cider", "cider"), ("Heritage Apple Butter", "preserve"), ("Maple Ginger Kvass", "brew")),
    "winter": (("Cellar Sauerkraut", "ferment"), ("Caraway Rye Starter", "starter"), ("Pear & Clove Chutney", "preserve")),
}

MAKER_KEYWORDS = frozenset({
    "cooking", "baking", "canning", "pickling", "fermentation",
    "brewing", "gardening", "farming", "food", "homesteading",
})


def ensure_fermentation_schema(conn: sqlite3.Connection) -> None:
    """Create the `cellar_batches` table and index if absent."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS cellar_batches (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            day            INTEGER NOT NULL,
            year           INTEGER NOT NULL,
            season         TEXT NOT NULL,
            product_name   TEXT NOT NULL,
            batch_kind     TEXT NOT NULL,
            maker_agent_id INTEGER REFERENCES agents(id),
            place_id       INTEGER REFERENCES places(id),
            jars_sold      INTEGER NOT NULL DEFAULT 0,
            revenue_cents  INTEGER NOT NULL DEFAULT 0,
            summary        TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_cellar_batches_day ON cellar_batches(day DESC)"
    )


def _pick_place(conn: sqlite3.Connection) -> tuple[int | None, str]:
    for nm in ("Old Mill Tavern", "Riverside Diner", "Miniville Community Center"):
        row = conn.execute(
            "SELECT id, name FROM places WHERE name = ? LIMIT 1", (nm,)
        ).fetchone()
        if row:
            return int(row["id"]), str(row["name"])
    row = conn.execute(
        "SELECT id, name FROM places WHERE kind IN ('food', 'civic', 'public') "
        "ORDER BY id ASC LIMIT 1"
    ).fetchone()
    if row:
        return int(row["id"]), str(row["name"])
    return None, "Old Mill Cellar"


def _pick_maker_and_buyers(conn: sqlite3.Connection, r):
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
        if tokens & MAKER_KEYWORDS:
            preferred.append(d)

    maker = r.choice(preferred if preferred else everyone)
    buyers = [
        x for x in everyone
        if x["id"] != maker["id"] and x["money_cents"] >= MIN_BUYER_WALLET_CENTS
    ]
    r.shuffle(buyers)
    return maker, buyers[: r.randint(2, 5)]


def daily_fermentation(conn: sqlite3.Connection, day: int, seed: str, force: bool = False) -> dict[str, Any]:
    """Potentially release a seasonal cider, pickle, or fermentation batch."""
    ensure_fermentation_schema(conn)
    existing = conn.execute(
        "SELECT id FROM cellar_batches WHERE day = ? LIMIT 1", (day,)
    ).fetchone()
    if existing and not force:
        return {"released": False, "reason": "already_released"}

    r = rng_for(seed, f"fermentation:{day}")
    if not force:
        last = conn.execute("SELECT MAX(day) AS d FROM cellar_batches").fetchone()
        last_day = int(last["d"]) if last and last["d"] is not None else -MAX_CADENCE_DAYS
        gap = day - last_day
        if gap < MIN_CADENCE_DAYS:
            return {"released": False, "reason": "cooldown"}
        if gap < MAX_CADENCE_DAYS and r.random() > P_SCHEDULE_IN_WINDOW:
            return {"released": False, "reason": "skipped"}

    maker, buyers = _pick_maker_and_buyers(conn, r)
    if not maker:
        return {"released": False, "reason": "no_maker"}

    year = date_of(day)[0]
    season = season_of(day)
    product_name, batch_kind = r.choice(SEASONAL_BATCHES.get(season, SEASONAL_BATCHES["autumn"]))
    place_id, place_name = _pick_place(conn)

    jars_sold = 0
    revenue_cents = 0
    for b in buyers:
        conn.execute(
            "UPDATE agent_state SET money_cents = money_cents - ?, hunger = MAX(0, hunger - 8), "
            "fun = MIN(100, fun + 3) WHERE agent_id = ?",
            (BOTTLE_PRICE_CENTS, b["id"]),
        )
        conn.execute(
            "UPDATE agent_state SET money_cents = money_cents + ? WHERE agent_id = ?",
            (BOTTLE_PRICE_CENTS, maker["id"]),
        )
        jars_sold += 1
        revenue_cents += BOTTLE_PRICE_CENTS

    conn.execute(
        "UPDATE agent_state SET fun = MIN(100, fun + 4), stress = MAX(0, stress - 2) "
        "WHERE agent_id = ?",
        (maker["id"],),
    )

    summary = (
        f"{maker['name']} jarred a batch of {product_name} at {place_name}, "
        f"selling {jars_sold} jars for ${revenue_cents / 100:.2f}."
    )

    conn.execute(
        """INSERT INTO cellar_batches
           (day, year, season, product_name, batch_kind, maker_agent_id,
            place_id, jars_sold, revenue_cents, summary)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            day, year, season, product_name, batch_kind, maker["id"],
            place_id, jars_sold, revenue_cents, summary,
        ),
    )

    emit(
        conn,
        day * TICKS_PER_DAY,
        "cellar_batch",
        place_id=place_id,
        a=maker["id"],
        importance=MAJOR if jars_sold >= 4 else NOTABLE,
        product_name=product_name,
        batch_kind=batch_kind,
        jars_sold=jars_sold,
        revenue_cents=revenue_cents,
        summary=summary,
    )

    return {
        "released": True,
        "product_name": product_name,
        "batch_kind": batch_kind,
        "jars_sold": jars_sold,
        "revenue_cents": revenue_cents,
        "summary": summary,
    }


def list_batches(conn: sqlite3.Connection, limit: int = 20) -> list[dict[str, Any]]:
    ensure_fermentation_schema(conn)
    rows = conn.execute(
        """SELECT c.*, a.name AS maker_name, p.name AS place_name
           FROM cellar_batches c
           LEFT JOIN agents a ON a.id = c.maker_agent_id
           LEFT JOIN places p ON p.id = c.place_id
           ORDER BY c.day DESC, c.id DESC
           LIMIT ?""",
        (limit,),
    ).fetchall()
    return [dict(r) for r in rows]


def fermentation_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    ensure_fermentation_schema(conn)
    stats = conn.execute(
        """SELECT COUNT(*) AS total_batches,
                  COALESCE(SUM(jars_sold), 0) AS total_jars_sold,
                  COALESCE(SUM(revenue_cents), 0) AS total_revenue_cents
           FROM cellar_batches"""
    ).fetchone()
    return {
        "total_batches": int(stats["total_batches"]) if stats else 0,
        "total_jars_sold": int(stats["total_jars_sold"]) if stats else 0,
        "total_revenue_cents": int(stats["total_revenue_cents"]) if stats else 0,
        "batches": list_batches(conn, limit=20),
    }
