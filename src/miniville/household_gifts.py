"""Conserved Cross-Household Alliance Gifts (v1.36).

Once every 7 days (<= 3 gifts per cycle), a prosperous resident
(wallet >= $120) belonging to an allied household sends a strictly conserved
$5 neighborly gift to a member of the partner household (`giver -> receiver`,
zero money created or destroyed), reinforcing trust and affinity across
household lines.
"""
from __future__ import annotations

import sqlite3
from typing import Any

from .events import MINOR, emit
from .timekeeper import TICKS_PER_DAY
from . import trust_ledger

CADENCE_DAYS = 7
GIVER_MIN_CENTS = 12_000
GIFT_AMOUNT_CENTS = 500
MAX_GIFTS_PER_CYCLE = 3


def ensure_household_gifts_schema(conn: sqlite3.Connection) -> None:
    """Create the `household_gifts` table and index if absent."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS household_gifts (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            day          INTEGER NOT NULL,
            giver_id     INTEGER NOT NULL REFERENCES agents(id),
            receiver_id  INTEGER NOT NULL REFERENCES agents(id),
            amount_cents INTEGER NOT NULL,
            summary      TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_household_gifts_day ON household_gifts(day DESC)"
    )


def _crisis_gift_amount(conn: sqlite3.Connection) -> int:
    try:
        urow = conn.execute(
            "SELECT grid_status FROM utility_days ORDER BY day DESC LIMIT 1"
        ).fetchone()
        if urow and urow["grid_status"] == "brownout":
            return GIFT_AMOUNT_CENTS * 2
    except sqlite3.OperationalError:
        pass
    try:
        wrow = conn.execute(
            "SELECT severity FROM weather_days ORDER BY day DESC LIMIT 1"
        ).fetchone()
        if wrow and wrow["severity"] is not None and int(wrow["severity"]) >= 2:
            return GIFT_AMOUNT_CENTS * 2
    except sqlite3.OperationalError:
        pass
    return GIFT_AMOUNT_CENTS


def maybe_exchange_alliance_gifts(
    conn: sqlite3.Connection,
    day: int,
    force: bool = False,
) -> dict[str, Any]:
    """Transfer up to `MAX_GIFTS_PER_CYCLE` strictly conserved gifts (doubled in crises)."""
    ensure_household_gifts_schema(conn)
    gift_cents = _crisis_gift_amount(conn)
    if not force:
        last = conn.execute("SELECT MAX(day) AS d FROM household_gifts").fetchone()
        if last and last["d"] is not None and (day - int(last["d"])) < CADENCE_DAYS:
            return {"held": False, "reason": "cooldown", "gifts": 0, "total_cents": 0}

    try:
        alliances = conn.execute(
            """
            SELECT hh_a_id, hh_b_id
            FROM household_alliances
            WHERE day = (SELECT MAX(day) FROM household_alliances)
            ORDER BY bridge_links DESC, avg_affinity DESC
            LIMIT 6
            """
        ).fetchall()
    except sqlite3.OperationalError:
        return {"held": False, "reason": "no_alliances_table", "gifts": 0, "total_cents": 0}

    if not alliances:
        return {"held": False, "reason": "no_alliances", "gifts": 0, "total_cents": 0}

    gifts = 0
    total_cents = 0
    for al in alliances:
        if gifts >= MAX_GIFTS_PER_CYCLE:
            break
        hh_a, hh_b = int(al["hh_a_id"]), int(al["hh_b_id"])
        giver = conn.execute(
            """
            SELECT a.id, a.name, s.money_cents
            FROM agents a JOIN agent_state s ON s.agent_id = a.id
            WHERE a.alive = 1 AND a.is_child = 0 AND a.household_id = ? AND s.money_cents >= ?
            ORDER BY s.money_cents DESC LIMIT 1
            """,
            (hh_a, GIVER_MIN_CENTS),
        ).fetchone()
        receiver = conn.execute(
            """
            SELECT a.id, a.name
            FROM agents a JOIN agent_state s ON s.agent_id = a.id
            WHERE a.alive = 1 AND a.is_child = 0 AND a.household_id = ?
            ORDER BY s.money_cents ASC LIMIT 1
            """,
            (hh_b,),
        ).fetchone()
        if not giver or not receiver:
            continue

        gid, rid = int(giver["id"]), int(receiver["id"])
        amt = min(gift_cents, int(giver["money_cents"]))
        conn.execute("UPDATE agent_state SET money_cents = money_cents - ? WHERE agent_id = ?", (amt, gid))
        conn.execute("UPDATE agent_state SET money_cents = money_cents + ? WHERE agent_id = ?", (amt, rid))

        trust_ledger.adjust_trust(conn, rid, gid, day, trust_delta=2.5, reliability_delta=1.5, reason="alliance_gift")
        lo, hi = (gid, rid) if gid < rid else (rid, gid)
        conn.execute(
            "UPDATE relationships SET affinity = MIN(100.0, affinity + 2.0) WHERE a_id = ? AND b_id = ?",
            (lo, hi),
        )
        label = "crisis alliance gift" if amt > GIFT_AMOUNT_CENTS else "alliance gift"
        summary = f"{giver['name']} sent a ${amt / 100:.2f} {label} to {receiver['name']}."
        conn.execute(
            "INSERT INTO household_gifts (day, giver_id, receiver_id, amount_cents, summary) VALUES (?, ?, ?, ?, ?)",
            (day, gid, rid, amt, summary),
        )
        try:
            from . import gossip
            gossip.ensure_gossip_schema(conn)
            conn.execute(
                """INSERT INTO gossip_items
                   (day, source_id, subject_id, sentiment, reach_count, trust_delta, summary)
                   VALUES (?, ?, ?, 'positive', 1, 1.5, ?)""",
                (day, rid, gid, summary),
            )
        except Exception:
            pass
        emit(conn, day * TICKS_PER_DAY, "alliance_gift", a=gid, b=rid, importance=MINOR, amount_cents=amt, summary=summary)
        gifts += 1
        total_cents += amt

    return {"held": gifts > 0, "gifts": gifts, "total_cents": total_cents}


def list_household_gifts(conn: sqlite3.Connection, limit: int = 15) -> list[dict[str, Any]]:
    ensure_household_gifts_schema(conn)
    rows = conn.execute(
        """
        SELECT g.*, gv.name AS giver_name, rc.name AS receiver_name
        FROM household_gifts g
        LEFT JOIN agents gv ON gv.id = g.giver_id
        LEFT JOIN agents rc ON rc.id = g.receiver_id
        ORDER BY g.day DESC, g.id DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [dict(row) for row in rows]


def household_gifts_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    ensure_household_gifts_schema(conn)
    stats = conn.execute(
        "SELECT COUNT(*) AS total_gifts, COALESCE(SUM(amount_cents), 0) AS total_cents FROM household_gifts"
    ).fetchone()
    return {
        "total_gifts": int(stats["total_gifts"]) if stats else 0,
        "total_cents": int(stats["total_cents"]) if stats else 0,
        "recent": list_household_gifts(conn, limit=10),
    }
