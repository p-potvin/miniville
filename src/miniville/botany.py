"""Botanical Conservatory & Town Apiary (v0.73).

Every 10-16 days, Miniville's conservatory stewards and beekeepers host
seasonal bloom shows, extract wildflower honey, or tend winterized hives.
Honey jars and beeswax bundles sell directly wallet-to-wallet from neighbors
to the keeper (100% conserved, zero minting).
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

HONEY_JAR_CENTS = 900
BEESWAX_BUNDLE_CENTS = 600
MIN_BUYER_WALLET_CENTS = 3_000

SEASONAL_BLOOMS: dict[str, tuple[str, ...]] = {
    "spring": ("Heritage Tulips", "Bleeding Hearts", "Cherry Blossoms", "Daffodil Terrace"),
    "summer": ("Damask Roses", "English Lavender", "Giant Sunflowers", "Blue Hydrangeas"),
    "autumn": ("Heirloom Dahlias", "Bronze Chrysanthemums", "Asters & Goldenrod", "Japanese Maples"),
    "winter": ("Forced Amaryllis", "Camellia Glasshouse", "Paperwhite Narcissus", "Evergreen Wreaths"),
}

HONEY_VARIETIES: tuple[str, ...] = (
    "Wildflower Honey",
    "Clover Blossom Honey",
    "Buckwheat Amber Honey",
    "Orchard Applewood Honey",
)

BOTANY_KEYWORDS = frozenset({
    "gardening", "botany", "flowers", "beekeeping", "nature",
    "herbs", "farming", "plants", "orchard", "composting",
})


def ensure_botany_schema(conn: sqlite3.Connection) -> None:
    """Create the `botany_events` table and index if absent."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS botany_events (
            id                INTEGER PRIMARY KEY AUTOINCREMENT,
            day               INTEGER NOT NULL,
            year              INTEGER NOT NULL,
            season            TEXT NOT NULL,
            event_kind        TEXT NOT NULL,
            crop_or_bloom     TEXT NOT NULL,
            weather_condition TEXT NOT NULL,
            keeper_agent_id   INTEGER REFERENCES agents(id),
            place_id          INTEGER REFERENCES places(id),
            jars_sold         INTEGER NOT NULL DEFAULT 0,
            revenue_cents     INTEGER NOT NULL DEFAULT 0,
            hive_health       INTEGER NOT NULL DEFAULT 85,
            summary           TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_botany_events_day ON botany_events(day DESC)"
    )


def _pick_conservatory(conn: sqlite3.Connection) -> tuple[int | None, str]:
    for nm in ("Greenhill Conservatory", "Lush Meadow Park", "Miniville Community Center"):
        row = conn.execute(
            "SELECT id, name FROM places WHERE name = ? LIMIT 1", (nm,)
        ).fetchone()
        if row:
            return int(row["id"]), str(row["name"])
    row = conn.execute(
        "SELECT id, name FROM places WHERE kind IN ('public', 'civic', 'leisure') ORDER BY id ASC LIMIT 1"
    ).fetchone()
    if row:
        return int(row["id"]), str(row["name"])
    return None, "Greenhill Conservatory"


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


def _pick_keeper_and_buyers(conn: sqlite3.Connection, r) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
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

    keepers: list[dict[str, Any]] = []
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
        if tokens & BOTANY_KEYWORDS:
            keepers.append(d)

    keeper = r.choice(keepers if keepers else everyone)
    buyers = [
        x for x in everyone
        if x["id"] != keeper["id"] and x["money_cents"] >= MIN_BUYER_WALLET_CENTS
    ]
    r.shuffle(buyers)
    return keeper, buyers[: r.randint(2, 6)]


def daily_botany(conn: sqlite3.Connection, day: int, seed: str, force: bool = False) -> dict[str, Any]:
    """Potentially run a botanical conservatory bloom show or apiary harvest."""
    ensure_botany_schema(conn)
    existing = conn.execute(
        "SELECT id FROM botany_events WHERE day = ? LIMIT 1", (day,)
    ).fetchone()
    if existing and not force:
        return {"held": False, "reason": "already_held"}

    r = rng_for(seed, f"botany:{day}")
    if not force:
        last = conn.execute("SELECT MAX(day) AS d FROM botany_events").fetchone()
        last_day = int(last["d"]) if last and last["d"] is not None else -MAX_CADENCE_DAYS
        gap = day - last_day
        if gap < MIN_CADENCE_DAYS:
            return {"held": False, "reason": "cooldown"}
        if gap < MAX_CADENCE_DAYS and r.random() > P_SCHEDULE_IN_WINDOW:
            return {"held": False, "reason": "skipped"}

    keeper, buyers = _pick_keeper_and_buyers(conn, r)
    if not keeper:
        return {"held": False, "reason": "no_keeper"}

    year = date_of(day)[0]
    season = season_of(day)
    cond = _weather_condition(conn, day)
    place_id, place_name = _pick_conservatory(conn)

    if cond in ("storm", "blizzard") and season in ("spring", "autumn"):
        event_kind = "frost_cover"
        crop = r.choice(SEASONAL_BLOOMS.get(season, SEASONAL_BLOOMS["spring"]))
        hive_health = r.randint(72, 88)
        price_each = 0
        summary = (
            f"{keeper['name']} rallied volunteers at {place_name} to cover "
            f"{crop} before the {cond}."
        )
    elif season in ("summer", "autumn") and r.random() < 0.55:
        event_kind = "honey_harvest"
        crop = r.choice(HONEY_VARIETIES)
        hive_health = r.randint(84, 99)
        price_each = HONEY_JAR_CENTS
        summary = ""
    elif season == "winter":
        event_kind = "winter_hive_care"
        crop = "Beeswax Candles & Hive Wrap"
        hive_health = r.randint(76, 92)
        price_each = BEESWAX_BUNDLE_CENTS
        summary = ""
    else:
        event_kind = "seasonal_bloom"
        crop = r.choice(SEASONAL_BLOOMS.get(season, SEASONAL_BLOOMS["spring"]))
        hive_health = r.randint(82, 97)
        price_each = 0
        summary = (
            f"{keeper['name']} opened the {crop} showcase at {place_name} "
            f"({cond} skies, hive health {hive_health}%)."
        )

    jars_sold = 0
    revenue_cents = 0
    if price_each > 0 and buyers:
        for b in buyers:
            conn.execute(
                "UPDATE agent_state SET money_cents = money_cents - ?, fun = MIN(100, fun + 4) "
                "WHERE agent_id = ?",
                (price_each, b["id"]),
            )
            conn.execute(
                "UPDATE agent_state SET money_cents = money_cents + ? WHERE agent_id = ?",
                (price_each, keeper["id"]),
            )
            jars_sold += 1
            revenue_cents += price_each

    conn.execute(
        "UPDATE agent_state SET fun = MIN(100, fun + 5), social = MIN(100, social + 2), "
        "stress = MAX(0, stress - 3) WHERE agent_id = ?",
        (keeper["id"],),
    )

    if not summary:
        if event_kind == "honey_harvest":
            summary = (
                f"{keeper['name']} harvested {crop} at {place_name}, selling {jars_sold} jars "
                f"for ${revenue_cents / 100:.2f} (hive health {hive_health}%)."
            )
        else:
            summary = (
                f"{keeper['name']} inspected the winter apiary at {place_name} and sold "
                f"{jars_sold} beeswax bundles for ${revenue_cents / 100:.2f}."
            )

    conn.execute(
        """INSERT INTO botany_events
           (day, year, season, event_kind, crop_or_bloom, weather_condition,
            keeper_agent_id, place_id, jars_sold, revenue_cents, hive_health, summary)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            day, year, season, event_kind, crop, cond, keeper["id"],
            place_id, jars_sold, revenue_cents, hive_health, summary,
        ),
    )

    emit(
        conn,
        day * TICKS_PER_DAY,
        "botany_event",
        place_id=place_id,
        a=keeper["id"],
        importance=MAJOR if event_kind == "honey_harvest" and jars_sold >= 4 else NOTABLE,
        event_kind=event_kind,
        crop_or_bloom=crop,
        jars_sold=jars_sold,
        revenue_cents=revenue_cents,
        hive_health=hive_health,
        summary=summary,
    )

    return {
        "held": True,
        "event_kind": event_kind,
        "crop_or_bloom": crop,
        "jars_sold": jars_sold,
        "revenue_cents": revenue_cents,
        "hive_health": hive_health,
        "summary": summary,
    }


def list_events(conn: sqlite3.Connection, limit: int = 20) -> list[dict[str, Any]]:
    ensure_botany_schema(conn)
    rows = conn.execute(
        """SELECT b.*, a.name AS keeper_name, p.name AS place_name
           FROM botany_events b
           LEFT JOIN agents a ON a.id = b.keeper_agent_id
           LEFT JOIN places p ON p.id = b.place_id
           ORDER BY b.day DESC, b.id DESC
           LIMIT ?""",
        (limit,),
    ).fetchall()
    return [dict(r) for r in rows]


def botany_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    ensure_botany_schema(conn)
    stats = conn.execute(
        """SELECT COUNT(*) AS total_events,
                  COALESCE(SUM(jars_sold), 0) AS total_jars_sold,
                  COALESCE(SUM(revenue_cents), 0) AS total_revenue_cents,
                  COALESCE(AVG(hive_health), 85.0) AS avg_hive_health
           FROM botany_events"""
    ).fetchone()
    return {
        "total_events": int(stats["total_events"]) if stats else 0,
        "total_jars_sold": int(stats["total_jars_sold"]) if stats else 0,
        "total_revenue_cents": int(stats["total_revenue_cents"]) if stats else 0,
        "avg_hive_health": round(float(stats["avg_hive_health"]), 1) if stats else 85.0,
        "events": list_events(conn, limit=20),
    }
