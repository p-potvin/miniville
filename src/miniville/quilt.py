"""Community Quilt Bee & Heirloom Patchwork Guild (v0.78).

Every 14-22 days, neighbors gather at the Community Center or a home to
stitch a collaborative heirloom quilt for a newborn, newlywed couple, elder,
or winter household. Contributors chip in a small conserved fabric kitty
(``contributor -> host``, $4 each) and the recipient gains warmth, morale,
and lasting community goodwill.
"""
from __future__ import annotations

import json
import sqlite3
from typing import Any

from .events import MAJOR, NOTABLE, emit
from .rng import rng_for
from .seasons import date_of, season_of
from .timekeeper import TICKS_PER_DAY

MIN_CADENCE_DAYS = 14
MAX_CADENCE_DAYS = 22
P_SCHEDULE_IN_WINDOW = 0.35

FABRIC_CONTRIB_CENTS = 400
MIN_CONTRIB_WALLET_CENTS = 3_000

PATTERNS: tuple[str, ...] = (
    "Log Cabin",
    "Double Wedding Ring",
    "Ohio Star",
    "Flying Geese",
    "Nine-Patch Star",
    "Grandmother's Flower Garden",
)

QUILT_KEYWORDS = frozenset({
    "quilting", "sewing", "knitting", "crochet", "crafts",
    "embroidery", "baking", "volunteering", "history", "art",
})


def ensure_quilt_schema(conn: sqlite3.Connection) -> None:
    """Create the `quilt_bees` table and index if absent."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS quilt_bees (
            id                  INTEGER PRIMARY KEY AUTOINCREMENT,
            day                 INTEGER NOT NULL,
            year                INTEGER NOT NULL,
            season              TEXT NOT NULL,
            pattern             TEXT NOT NULL,
            occasion            TEXT NOT NULL,
            host_agent_id       INTEGER REFERENCES agents(id),
            recipient_agent_id  INTEGER REFERENCES agents(id),
            place_id            INTEGER REFERENCES places(id),
            stitchers_count     INTEGER NOT NULL DEFAULT 0,
            fabric_kitty_cents  INTEGER NOT NULL DEFAULT 0,
            summary             TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_quilt_bees_day ON quilt_bees(day DESC)"
    )


def _pick_place(conn: sqlite3.Connection) -> tuple[int | None, str]:
    for nm in ("Miniville Community Center", "Miniville Public Library", "Town Hall"):
        row = conn.execute(
            "SELECT id, name FROM places WHERE name = ? LIMIT 1", (nm,)
        ).fetchone()
        if row:
            return int(row["id"]), str(row["name"])
    row = conn.execute(
        "SELECT id, name FROM places WHERE kind IN ('civic', 'public') ORDER BY id ASC LIMIT 1"
    ).fetchone()
    if row:
        return int(row["id"]), str(row["name"])
    return None, "Miniville Community Center"


def _pick_participants(conn: sqlite3.Connection, r):
    rows = conn.execute(
        """SELECT a.id, a.name, a.age, a.hobbies_json, a.skills_json,
                  COALESCE(s.money_cents, 0) AS money_cents
           FROM agents a
           LEFT JOIN agent_state s ON s.agent_id = a.id
           WHERE a.alive = 1 AND a.is_child = 0
           ORDER BY a.id ASC"""
    ).fetchall()
    if len(rows) < 2:
        return None, None, []

    preferred: list[dict[str, Any]] = []
    everyone: list[dict[str, Any]] = []
    for row in rows:
        d = {
            "id": int(row["id"]),
            "name": str(row["name"]),
            "age": int(row["age"]),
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
        if tokens & QUILT_KEYWORDS:
            preferred.append(d)

    host = r.choice(preferred if preferred else everyone)
    others = [x for x in everyone if x["id"] != host["id"]]
    elders = [x for x in others if x["age"] >= 60]
    recipient = r.choice(elders if elders else others)
    stitchers = [x for x in others if x["id"] != recipient["id"]]
    r.shuffle(stitchers)
    return host, recipient, stitchers[: r.randint(2, 6)]


def daily_quilt(conn: sqlite3.Connection, day: int, seed: str, force: bool = False) -> dict[str, Any]:
    """Potentially host a community quilting bee and gift an heirloom quilt."""
    ensure_quilt_schema(conn)
    existing = conn.execute(
        "SELECT id FROM quilt_bees WHERE day = ? LIMIT 1", (day,)
    ).fetchone()
    if existing and not force:
        return {"held": False, "reason": "already_held"}

    r = rng_for(seed, f"quilt:{day}")
    if not force:
        last = conn.execute("SELECT MAX(day) AS d FROM quilt_bees").fetchone()
        last_day = int(last["d"]) if last and last["d"] is not None else -MAX_CADENCE_DAYS
        gap = day - last_day
        if gap < MIN_CADENCE_DAYS:
            return {"held": False, "reason": "cooldown"}
        if gap < MAX_CADENCE_DAYS and r.random() > P_SCHEDULE_IN_WINDOW:
            return {"held": False, "reason": "skipped"}

    host, recipient, stitchers = _pick_participants(conn, r)
    if not host or not recipient:
        return {"held": False, "reason": "not_enough_people"}

    year = date_of(day)[0]
    season = season_of(day)
    pattern = r.choice(PATTERNS)
    occasion = (
        "winter_warmth"
        if season == "winter"
        else ("elder_keepsake" if recipient["age"] >= 60 else "neighbor_gift")
    )
    place_id, place_name = _pick_place(conn)

    fabric_kitty_cents = 0
    for st in stitchers:
        conn.execute(
            "UPDATE agent_state SET fun = MIN(100, fun + 4), social = MIN(100, social + 4), "
            "stress = MAX(0, stress - 2) WHERE agent_id = ?",
            (st["id"],),
        )
        if st["money_cents"] >= MIN_CONTRIB_WALLET_CENTS:
            conn.execute(
                "UPDATE agent_state SET money_cents = money_cents - ? WHERE agent_id = ?",
                (FABRIC_CONTRIB_CENTS, st["id"]),
            )
            conn.execute(
                "UPDATE agent_state SET money_cents = money_cents + ? WHERE agent_id = ?",
                (FABRIC_CONTRIB_CENTS, host["id"]),
            )
            fabric_kitty_cents += FABRIC_CONTRIB_CENTS

    conn.execute(
        "UPDATE agent_state SET fun = MIN(100, fun + 5), social = MIN(100, social + 4), "
        "stress = MAX(0, stress - 3) WHERE agent_id = ?",
        (host["id"],),
    )
    conn.execute(
        "UPDATE agent_state SET fun = MIN(100, fun + 7), social = MIN(100, social + 5), "
        "stress = MAX(0, stress - 5) WHERE agent_id = ?",
        (recipient["id"],),
    )

    stitchers_count = len(stitchers) + 1
    summary = (
        f"{host['name']} led {stitchers_count} stitchers at {place_name} to finish a "
        f"{pattern} heirloom quilt for {recipient['name']} (${fabric_kitty_cents / 100:.2f} fabric kitty)."
    )

    conn.execute(
        """INSERT INTO quilt_bees
           (day, year, season, pattern, occasion, host_agent_id, recipient_agent_id,
            place_id, stitchers_count, fabric_kitty_cents, summary)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            day, year, season, pattern, occasion, host["id"], recipient["id"],
            place_id, stitchers_count, fabric_kitty_cents, summary,
        ),
    )

    emit(
        conn,
        day * TICKS_PER_DAY,
        "quilt_bee",
        place_id=place_id,
        a=host["id"],
        b=recipient["id"],
        importance=MAJOR if occasion == "winter_warmth" else NOTABLE,
        pattern=pattern,
        occasion=occasion,
        stitchers_count=stitchers_count,
        fabric_kitty_cents=fabric_kitty_cents,
        summary=summary,
    )

    return {
        "held": True,
        "pattern": pattern,
        "occasion": occasion,
        "stitchers_count": stitchers_count,
        "fabric_kitty_cents": fabric_kitty_cents,
        "summary": summary,
    }


def list_bees(conn: sqlite3.Connection, limit: int = 20) -> list[dict[str, Any]]:
    ensure_quilt_schema(conn)
    rows = conn.execute(
        """SELECT q.*, ah.name AS host_name, ar.name AS recipient_name, p.name AS place_name
           FROM quilt_bees q
           LEFT JOIN agents ah ON ah.id = q.host_agent_id
           LEFT JOIN agents ar ON ar.id = q.recipient_agent_id
           LEFT JOIN places p ON p.id = q.place_id
           ORDER BY q.day DESC, q.id DESC
           LIMIT ?""",
        (limit,),
    ).fetchall()
    return [dict(r) for r in rows]


def quilt_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    ensure_quilt_schema(conn)
    stats = conn.execute(
        """SELECT COUNT(*) AS total_bees,
                  COALESCE(SUM(stitchers_count), 0) AS total_stitchers,
                  COALESCE(SUM(fabric_kitty_cents), 0) AS total_fabric_kitty_cents
           FROM quilt_bees"""
    ).fetchone()
    return {
        "total_bees": int(stats["total_bees"]) if stats else 0,
        "total_stitchers": int(stats["total_stitchers"]) if stats else 0,
        "total_fabric_kitty_cents": int(stats["total_fabric_kitty_cents"]) if stats else 0,
        "bees": list_bees(conn, limit=20),
    }
