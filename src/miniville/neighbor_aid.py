"""Clique & High-Trust Mutual Aid Fund (v1.16).

When a resident drops below a low-cash threshold (< $15), a trusted ally
(trust >= 65.0, wallet >= $80) transfers a strictly conserved $10 micro-aid
gift directly (`helper -> recipient`, zero money created or destroyed),
reinforcing interpersonal trust and reliability.

All queries are indexed and bounded (<= 4 transfers/day, O(1) RAM).
"""
from __future__ import annotations

import sqlite3
from typing import Any

from .events import NOTABLE, emit
from .timekeeper import TICKS_PER_DAY
from . import trust_ledger

LOW_CASH_CENTS = 1_500
HELPER_MIN_CENTS = 8_000
AID_AMOUNT_CENTS = 1_000
MIN_HELPER_TRUST = 65.0
MAX_TRANSFERS_PER_DAY = 4


def ensure_neighbor_aid_schema(conn: sqlite3.Connection) -> None:
    """Create the `mutual_aid_events` table and index if absent."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS mutual_aid_events (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            day          INTEGER NOT NULL,
            helper_id    INTEGER NOT NULL REFERENCES agents(id),
            recipient_id INTEGER NOT NULL REFERENCES agents(id),
            amount_cents INTEGER NOT NULL,
            summary      TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_mutual_aid_events_day ON mutual_aid_events(day DESC)"
    )


def _find_helper(conn: sqlite3.Connection, recipient_id: int) -> dict[str, Any] | None:
    """Find a trusted, solvent neighbor willing to spot `recipient_id` $10."""
    row = conn.execute(
        """
        SELECT a.id, a.name, s.money_cents, t.trust
        FROM trust_scores t
        JOIN agents a ON a.id = t.a_id AND a.alive = 1 AND a.is_child = 0
        JOIN agent_state s ON s.agent_id = a.id
        WHERE t.b_id = ?
          AND t.a_id != ?
          AND t.trust >= ?
          AND s.money_cents >= ?
        ORDER BY t.trust DESC, s.money_cents DESC
        LIMIT 1
        """,
        (recipient_id, recipient_id, MIN_HELPER_TRUST, HELPER_MIN_CENTS),
    ).fetchone()
    return dict(row) if row else None


def daily_mutual_aid(conn: sqlite3.Connection, day: int, seed: str = "") -> dict[str, Any]:
    """Run up to `MAX_TRANSFERS_PER_DAY` conserved micro-aid transfers."""
    ensure_neighbor_aid_schema(conn)
    if conn.execute("SELECT id FROM mutual_aid_events WHERE day = ? LIMIT 1", (day,)).fetchone():
        return {"held": False, "reason": "already_run", "count": 0, "total_cents": 0}

    needy = conn.execute(
        """
        SELECT a.id, a.name, s.money_cents
        FROM agents a
        JOIN agent_state s ON s.agent_id = a.id
        WHERE a.alive = 1 AND a.is_child = 0 AND s.money_cents < ?
        ORDER BY s.money_cents ASC
        LIMIT 12
        """,
        (LOW_CASH_CENTS,),
    ).fetchall()

    if not needy:
        return {"held": False, "reason": "no_need", "count": 0, "total_cents": 0}

    count = 0
    total_cents = 0
    for rec in needy:
        if count >= MAX_TRANSFERS_PER_DAY:
            break
        rec_id = int(rec["id"])
        helper = _find_helper(conn, rec_id)
        if not helper:
            continue
        helper_id = int(helper["id"])

        # Strict conserved transfer: helper -> recipient
        conn.execute(
            "UPDATE agent_state SET money_cents = money_cents - ? WHERE agent_id = ?",
            (AID_AMOUNT_CENTS, helper_id),
        )
        conn.execute(
            "UPDATE agent_state SET money_cents = money_cents + ? WHERE agent_id = ?",
            (AID_AMOUNT_CENTS, rec_id),
        )
        trust_ledger.adjust_trust(
            conn, rec_id, helper_id, day,
            trust_delta=4.0, reliability_delta=4.0, grudge_delta=-2.0, reason="mutual_aid_received",
        )
        trust_ledger.adjust_trust(
            conn, helper_id, rec_id, day,
            trust_delta=1.0, reason="mutual_aid_given",
        )

        summary = f"{helper['name']} spotted {rec['name']} ${AID_AMOUNT_CENTS / 100:.2f} in mutual aid."
        conn.execute(
            """
            INSERT INTO mutual_aid_events (day, helper_id, recipient_id, amount_cents, summary)
            VALUES (?, ?, ?, ?, ?)
            """,
            (day, helper_id, rec_id, AID_AMOUNT_CENTS, summary),
        )
        try:
            from . import gossip
            gossip.ensure_gossip_schema(conn)
            conn.execute(
                """INSERT INTO gossip_items
                   (day, source_id, subject_id, sentiment, reach_count, trust_delta, summary)
                   VALUES (?, ?, ?, 'positive', 2, 1.5, ?)""",
                (day, rec_id, helper_id, summary),
            )
        except Exception:
            pass
        emit(
            conn, day * TICKS_PER_DAY, "mutual_aid",
            a=helper_id, b=rec_id, importance=NOTABLE,
            amount_cents=AID_AMOUNT_CENTS, summary=summary,
        )
        count += 1
        total_cents += AID_AMOUNT_CENTS

    return {"held": count > 0, "count": count, "total_cents": total_cents}


def list_mutual_aid(conn: sqlite3.Connection, limit: int = 20) -> list[dict[str, Any]]:
    ensure_neighbor_aid_schema(conn)
    rows = conn.execute(
        """
        SELECT m.*,
               h.name AS helper_name,
               r.name AS recipient_name
        FROM mutual_aid_events m
        LEFT JOIN agents h ON h.id = m.helper_id
        LEFT JOIN agents r ON r.id = m.recipient_id
        ORDER BY m.day DESC, m.id DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [dict(row) for row in rows]


def mutual_aid_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    ensure_neighbor_aid_schema(conn)
    stats = conn.execute(
        """
        SELECT COUNT(*) AS total_transfers,
               COALESCE(SUM(amount_cents), 0) AS total_cents
        FROM mutual_aid_events
        """
    ).fetchone()
    return {
        "total_transfers": int(stats["total_transfers"]) if stats else 0,
        "total_cents": int(stats["total_cents"]) if stats else 0,
        "recent": list_mutual_aid(conn, limit=15),
    }
