"""Pottery Kiln & Town Ceramics Studio (v0.76).

Every 12-18 days, potters and studio regulars fire the wood-and-brick kiln
with stoneware mugs, bowls, pitchers, and glazed vases. Finished pieces sell
wallet-to-wallet from collectors to the potter (``buyer -> potter``, 100%
conserved). Occasional thermal-shock kiln cracks add realistic craft drama.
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

PIECE_PRICE_CENTS = 1_400
MIN_BUYER_WALLET_CENTS = 4_000
KILN_CRACK_PROB = 0.14

GLAZES: tuple[str, ...] = (
    "Celadon Ash",
    "Iron Tenmoku",
    "Cobalt River",
    "Shino Peach",
    "Speckled Oatmeal",
    "Copper Red",
)

FORMS: tuple[str, ...] = (
    "Stoneware Mugs",
    "Mixing Bowls",
    "Pour-Over Drippers",
    "Table Pitchers",
    "Bud Vases",
    "Tea Caddies",
)

CRAFT_KEYWORDS = frozenset({
    "pottery", "ceramics", "clay", "sculpting", "art",
    "crafting", "woodworking", "painting", "design", "diy",
})


def ensure_ceramics_schema(conn: sqlite3.Connection) -> None:
    """Create the `kiln_firings` table and index if absent."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS kiln_firings (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            day             INTEGER NOT NULL,
            year            INTEGER NOT NULL,
            season          TEXT NOT NULL,
            glaze           TEXT NOT NULL,
            form            TEXT NOT NULL,
            outcome         TEXT NOT NULL,
            potter_agent_id INTEGER REFERENCES agents(id),
            place_id        INTEGER REFERENCES places(id),
            pieces_sold     INTEGER NOT NULL DEFAULT 0,
            revenue_cents   INTEGER NOT NULL DEFAULT 0,
            summary         TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_kiln_firings_day ON kiln_firings(day DESC)"
    )


def _pick_studio(conn: sqlite3.Connection) -> tuple[int | None, str]:
    for nm in ("Miniville Community Center", "Old Mill Quarter", "Flats Auto & Hardware"):
        row = conn.execute(
            "SELECT id, name FROM places WHERE name = ? LIMIT 1", (nm,)
        ).fetchone()
        if row:
            return int(row["id"]), str(row["name"])
    row = conn.execute(
        "SELECT id, name FROM places WHERE kind IN ('civic', 'public', 'shop', 'workplace') "
        "ORDER BY id ASC LIMIT 1"
    ).fetchone()
    if row:
        return int(row["id"]), str(row["name"])
    return None, "Town Kiln Studio"


def _pick_potter_and_buyers(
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
        if tokens & CRAFT_KEYWORDS:
            preferred.append(d)

    potter = r.choice(preferred if preferred else everyone)
    buyers = [
        x for x in everyone
        if x["id"] != potter["id"] and x["money_cents"] >= MIN_BUYER_WALLET_CENTS
    ]
    r.shuffle(buyers)
    return potter, buyers[: r.randint(1, 4)]


def daily_ceramics(conn: sqlite3.Connection, day: int, seed: str, force: bool = False) -> dict[str, Any]:
    """Potentially run a kiln firing and studio pottery sale."""
    ensure_ceramics_schema(conn)
    existing = conn.execute(
        "SELECT id FROM kiln_firings WHERE day = ? LIMIT 1", (day,)
    ).fetchone()
    if existing and not force:
        return {"fired": False, "reason": "already_fired"}

    r = rng_for(seed, f"ceramics:{day}")
    if not force:
        last = conn.execute("SELECT MAX(day) AS d FROM kiln_firings").fetchone()
        last_day = int(last["d"]) if last and last["d"] is not None else -MAX_CADENCE_DAYS
        gap = day - last_day
        if gap < MIN_CADENCE_DAYS:
            return {"fired": False, "reason": "cooldown"}
        if gap < MAX_CADENCE_DAYS and r.random() > P_SCHEDULE_IN_WINDOW:
            return {"fired": False, "reason": "skipped"}

    potter, buyers = _pick_potter_and_buyers(conn, r)
    if not potter:
        return {"fired": False, "reason": "no_potter"}

    year = date_of(day)[0]
    season = season_of(day)
    glaze = r.choice(GLAZES)
    form = r.choice(FORMS)
    place_id, place_name = _pick_studio(conn)

    cracked = r.random() < KILN_CRACK_PROB
    pieces_sold = 0
    revenue_cents = 0

    if cracked:
        outcome = "kiln_crack"
        conn.execute(
            "UPDATE agent_state SET stress = MIN(100, stress + 4) WHERE agent_id = ?",
            (potter["id"],),
        )
        summary = (
            f"Thermal shock cracked {potter['name']}'s {glaze} {form.lower()} firing "
            f"at {place_name}."
        )
    else:
        outcome = "clean_firing"
        for b in buyers:
            conn.execute(
                "UPDATE agent_state SET money_cents = money_cents - ?, fun = MIN(100, fun + 4) "
                "WHERE agent_id = ?",
                (PIECE_PRICE_CENTS, b["id"]),
            )
            conn.execute(
                "UPDATE agent_state SET money_cents = money_cents + ? WHERE agent_id = ?",
                (PIECE_PRICE_CENTS, potter["id"]),
            )
            pieces_sold += 1
            revenue_cents += PIECE_PRICE_CENTS
        conn.execute(
            "UPDATE agent_state SET fun = MIN(100, fun + 6), stress = MAX(0, stress - 3) "
            "WHERE agent_id = ?",
            (potter["id"],),
        )
        summary = (
            f"{potter['name']} unloaded {glaze} {form} at {place_name}, selling "
            f"{pieces_sold} pieces for ${revenue_cents / 100:.2f}."
        )

    conn.execute(
        """INSERT INTO kiln_firings
           (day, year, season, glaze, form, outcome, potter_agent_id,
            place_id, pieces_sold, revenue_cents, summary)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            day, year, season, glaze, form, outcome, potter["id"],
            place_id, pieces_sold, revenue_cents, summary,
        ),
    )

    emit(
        conn,
        day * TICKS_PER_DAY,
        "kiln_firing",
        place_id=place_id,
        a=potter["id"],
        importance=MAJOR if (outcome == "clean_firing" and pieces_sold >= 3) else NOTABLE,
        glaze=glaze,
        form=form,
        outcome=outcome,
        pieces_sold=pieces_sold,
        revenue_cents=revenue_cents,
        summary=summary,
    )

    return {
        "fired": True,
        "outcome": outcome,
        "glaze": glaze,
        "form": form,
        "pieces_sold": pieces_sold,
        "revenue_cents": revenue_cents,
        "summary": summary,
    }


def list_firings(conn: sqlite3.Connection, limit: int = 20) -> list[dict[str, Any]]:
    ensure_ceramics_schema(conn)
    rows = conn.execute(
        """SELECT k.*, a.name AS potter_name, p.name AS place_name
           FROM kiln_firings k
           LEFT JOIN agents a ON a.id = k.potter_agent_id
           LEFT JOIN places p ON p.id = k.place_id
           ORDER BY k.day DESC, k.id DESC
           LIMIT ?""",
        (limit,),
    ).fetchall()
    return [dict(r) for r in rows]


def ceramics_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    ensure_ceramics_schema(conn)
    stats = conn.execute(
        """SELECT COUNT(*) AS total_firings,
                  COALESCE(SUM(CASE WHEN outcome = 'kiln_crack' THEN 1 ELSE 0 END), 0) AS cracks,
                  COALESCE(SUM(pieces_sold), 0) AS total_pieces_sold,
                  COALESCE(SUM(revenue_cents), 0) AS total_revenue_cents
           FROM kiln_firings"""
    ).fetchone()
    return {
        "total_firings": int(stats["total_firings"]) if stats else 0,
        "cracks": int(stats["cracks"]) if stats else 0,
        "total_pieces_sold": int(stats["total_pieces_sold"]) if stats else 0,
        "total_revenue_cents": int(stats["total_revenue_cents"]) if stats else 0,
        "firings": list_firings(conn, limit=20),
    }
