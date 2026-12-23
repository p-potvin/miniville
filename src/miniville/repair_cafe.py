"""Fix-It Repair Cafe & Tool-Mending Nights (v0.89).

Every 10-16 days, volunteer tinkerers gather at Miniville Community Center or
Town Hardware / Workshop to mend radios, bicycles, lamps, sewing machines, and
toasters. Neighbors reimburse spare parts directly to the volunteer tinkerer
(``owner -> tinkerer``, $5 per repaired item, 100% conserved) while gaining
stress relief, fun, and social warmth.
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
P_SCHEDULE_IN_WINDOW = 0.38

PARTS_FEE_CENTS = 500
MIN_OWNER_WALLET_CENTS = 2_500

ITEMS: tuple[str, ...] = (
    "vintage radio",
    "commuter bicycle",
    "brass table lamp",
    "sewing machine",
    "chrome toaster",
    "wooden rocking chair",
)

TINKER_KEYWORDS = frozenset({
    "woodworking", "engineering", "electronics", "repair", "tinkering",
    "sewing", "crafts", "cycling", "tools", "diy", "mechanics",
})


def ensure_repair_cafe_schema(conn: sqlite3.Connection) -> None:
    """Create the `repair_sessions` table and index if absent."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS repair_sessions (
            id                INTEGER PRIMARY KEY AUTOINCREMENT,
            day               INTEGER NOT NULL,
            year              INTEGER NOT NULL,
            season            TEXT NOT NULL,
            featured_item     TEXT NOT NULL,
            tinkerer_agent_id INTEGER REFERENCES agents(id),
            place_id          INTEGER REFERENCES places(id),
            items_repaired    INTEGER NOT NULL DEFAULT 0,
            parts_fee_cents   INTEGER NOT NULL DEFAULT 0,
            summary           TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_repair_sessions_day ON repair_sessions(day DESC)"
    )


def _pick_place(conn: sqlite3.Connection) -> tuple[int | None, str]:
    for nm in ("Miniville Community Center", "Old Mill Workshop", "Town Library"):
        row = conn.execute("SELECT id, name FROM places WHERE name = ? LIMIT 1", (nm,)).fetchone()
        if row:
            return int(row["id"]), str(row["name"])
    row = conn.execute(
        "SELECT id, name FROM places WHERE kind IN ('public', 'civic', 'work', 'leisure') ORDER BY id ASC LIMIT 1"
    ).fetchone()
    return (int(row["id"]), str(row["name"])) if row else (None, "Community Workbench")


def daily_repair_cafe(conn: sqlite3.Connection, day: int, seed: str, force: bool = False) -> dict[str, Any]:
    """Potentially host a Fix-It Repair Cafe & Tool-Mending Night."""
    ensure_repair_cafe_schema(conn)
    if conn.execute("SELECT id FROM repair_sessions WHERE day = ? LIMIT 1", (day,)).fetchone() and not force:
        return {"held": False, "reason": "already_held"}
    r = rng_for(seed, f"repair_cafe:{day}")
    if not force:
        last = conn.execute("SELECT MAX(day) AS d FROM repair_sessions").fetchone()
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
        if tokens & TINKER_KEYWORDS:
            preferred.append(d)

    tinkerer = r.choice(preferred if preferred else everyone)
    owners = [x for x in everyone if x["id"] != tinkerer["id"]]
    r.shuffle(owners)
    owners = owners[: r.randint(min(2, len(owners)), min(6, len(owners)))]

    year, season = date_of(day)[0], season_of(day)
    featured_item = r.choice(ITEMS)
    place_id, place_name = _pick_place(conn)

    parts_fee_cents = 0
    items_repaired = 0
    for ow in owners:
        items_repaired += 1
        conn.execute(
            "UPDATE agent_state SET stress = MAX(0, stress - 5), fun = MIN(100, fun + 4), "
            "social = MIN(100, social + 3) WHERE agent_id = ?",
            (ow["id"],),
        )
        if ow["money_cents"] >= MIN_OWNER_WALLET_CENTS and r.random() < 0.75:
            conn.execute(
                "UPDATE agent_state SET money_cents = money_cents - ? WHERE agent_id = ?",
                (PARTS_FEE_CENTS, ow["id"]),
            )
            conn.execute(
                "UPDATE agent_state SET money_cents = money_cents + ? WHERE agent_id = ?",
                (PARTS_FEE_CENTS, tinkerer["id"]),
            )
            parts_fee_cents += PARTS_FEE_CENTS

    conn.execute(
        "UPDATE agent_state SET fun = MIN(100, fun + 5), social = MIN(100, social + 4), "
        "stress = MAX(0, stress - 2) WHERE agent_id = ?",
        (tinkerer["id"],),
    )

    summary = (
        f"{tinkerer['name']} hosted Repair Cafe at {place_name}, mending {items_repaired} "
        f"items including a {featured_item} (${parts_fee_cents / 100:.2f} spare-parts reimbursed)."
    )
    conn.execute(
        """INSERT INTO repair_sessions
           (day, year, season, featured_item, tinkerer_agent_id, place_id,
            items_repaired, parts_fee_cents, summary)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (day, year, season, featured_item, tinkerer["id"], place_id, items_repaired, parts_fee_cents, summary),
    )
    emit(
        conn, day * TICKS_PER_DAY, "repair_cafe",
        place_id=place_id, a=tinkerer["id"],
        importance=MAJOR if items_repaired >= 5 else NOTABLE,
        featured_item=featured_item, items_repaired=items_repaired,
        parts_fee_cents=parts_fee_cents, summary=summary,
    )
    return {
        "held": True,
        "featured_item": featured_item,
        "items_repaired": items_repaired,
        "parts_fee_cents": parts_fee_cents,
        "summary": summary,
    }


def list_sessions(conn: sqlite3.Connection, limit: int = 20) -> list[dict[str, Any]]:
    ensure_repair_cafe_schema(conn)
    rows = conn.execute(
        """SELECT r.*, a.name AS tinkerer_name, p.name AS place_name
           FROM repair_sessions r
           LEFT JOIN agents a ON a.id = r.tinkerer_agent_id
           LEFT JOIN places p ON p.id = r.place_id
           ORDER BY r.day DESC, r.id DESC LIMIT ?""",
        (limit,),
    ).fetchall()
    return [dict(row) for row in rows]


def repair_cafe_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    ensure_repair_cafe_schema(conn)
    stats = conn.execute(
        """SELECT COUNT(*) AS total_sessions,
                  COALESCE(SUM(items_repaired), 0) AS total_items_repaired,
                  COALESCE(SUM(parts_fee_cents), 0) AS total_parts_fee_cents
           FROM repair_sessions"""
    ).fetchone()
    return {
        "total_sessions": int(stats["total_sessions"]) if stats else 0,
        "total_items_repaired": int(stats["total_items_repaired"]) if stats else 0,
        "total_parts_fee_cents": int(stats["total_parts_fee_cents"]) if stats else 0,
        "sessions": list_sessions(conn, limit=20),
    }
