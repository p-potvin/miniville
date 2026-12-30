"""Mediator-Brokered Reconciliation & Truces (v1.12).

Counterbalances rivalries and negative gossip with bounded peace-making:
when two residents carry an active grudge (`grudge >= 15.0`) and share a
trusted mutual connection (`trust >= 60.0` toward both), the mediator can
broker a truce—cutting both sides' grudge, restoring trust, gently warming
their `relationships.affinity`, and recording the outcome in SQLite.

All queries are indexed and strictly capped (`<= 6` truces/day, O(1) RAM).
"""
from __future__ import annotations

import sqlite3
from typing import Any

from .events import NOTABLE, emit
from .timekeeper import TICKS_PER_DAY
from . import trust_ledger

MIN_GRUDGE_FOR_TRUCE = 15.0
MIN_MEDIATOR_TRUST = 60.0
MAX_TRUCES_PER_DAY = 6
TRUCE_GRUDGE_DROP = -10.0
TRUCE_TRUST_LIFT = 6.0
TRUCE_AFFINITY_LIFT = 8.0


def ensure_reconciliation_schema(conn: sqlite3.Connection) -> None:
    """Create the `reconciliation_truces` table and index if absent."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS reconciliation_truces (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            day         INTEGER NOT NULL,
            mediator_id INTEGER NOT NULL REFERENCES agents(id),
            a_id        INTEGER NOT NULL REFERENCES agents(id),
            b_id        INTEGER NOT NULL REFERENCES agents(id),
            grudge_drop REAL NOT NULL DEFAULT 0.0,
            summary     TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_reconciliation_truces_day ON reconciliation_truces(day DESC)"
    )


def _find_mediator(conn: sqlite3.Connection, a_id: int, b_id: int) -> dict[str, Any] | None:
    """Find a living resident trusted highly (`>= 60`) by both `a_id` and `b_id`."""
    row = conn.execute(
        """
        SELECT ag.id, ag.name, (t1.trust + t2.trust) / 2.0 AS combined_trust
        FROM trust_scores t1
        JOIN trust_scores t2
          ON t1.b_id = t2.b_id
        JOIN agents ag
          ON ag.id = t1.b_id AND ag.alive = 1 AND ag.is_child = 0
        WHERE t1.a_id = ?
          AND t2.a_id = ?
          AND t1.trust >= ?
          AND t2.trust >= ?
          AND t1.b_id NOT IN (?, ?)
        ORDER BY combined_trust DESC
        LIMIT 1
        """,
        (a_id, b_id, MIN_MEDIATOR_TRUST, MIN_MEDIATOR_TRUST, a_id, b_id),
    ).fetchone()
    return dict(row) if row else None


def daily_reconciliations(conn: sqlite3.Connection, day: int, seed: str = "") -> dict[str, Any]:
    """Broker up to `MAX_TRUCES_PER_DAY` reconciliations for active grudges."""
    ensure_reconciliation_schema(conn)
    if conn.execute("SELECT id FROM reconciliation_truces WHERE day = ? LIMIT 1", (day,)).fetchone():
        return {"held": False, "reason": "already_run", "truces": 0}

    try:
        grudges = conn.execute(
            """
            SELECT a_id, b_id, grudge
            FROM trust_scores
            WHERE grudge >= ?
            ORDER BY grudge DESC
            LIMIT 25
            """,
            (MIN_GRUDGE_FOR_TRUCE,),
        ).fetchall()
    except sqlite3.OperationalError:
        return {"held": False, "reason": "no_trust_table", "truces": 0}

    if not grudges:
        return {"held": False, "reason": "no_grudges", "truces": 0}

    seen_pairs: set[tuple[int, int]] = set()
    created = 0

    for row in grudges:
        if created >= MAX_TRUCES_PER_DAY:
            break
        a_id, b_id = int(row["a_id"]), int(row["b_id"])
        lo, hi = (a_id, b_id) if a_id < b_id else (b_id, a_id)
        if (lo, hi) in seen_pairs:
            continue
        seen_pairs.add((lo, hi))

        mediator = _find_mediator(conn, a_id, b_id)
        if not mediator:
            continue

        trust_ledger.adjust_trust(
            conn, a_id, b_id, day,
            trust_delta=TRUCE_TRUST_LIFT, grudge_delta=TRUCE_GRUDGE_DROP, reason="truce_mediated",
        )
        trust_ledger.adjust_trust(
            conn, b_id, a_id, day,
            trust_delta=TRUCE_TRUST_LIFT, grudge_delta=TRUCE_GRUDGE_DROP, reason="truce_mediated",
        )
        conn.execute(
            """
            UPDATE relationships
            SET affinity = MIN(100.0, affinity + ?),
                last_met_tick = ?
            WHERE a_id = ? AND b_id = ?
            """,
            (TRUCE_AFFINITY_LIFT, day * TICKS_PER_DAY, lo, hi),
        )

        names = {
            int(r["id"]): str(r["name"])
            for r in conn.execute(
                "SELECT id, name FROM agents WHERE id IN (?, ?)", (lo, hi)
            ).fetchall()
        }
        summary = (
            f"{mediator['name']} mediated a truce between "
            f"{names.get(lo, 'someone')} and {names.get(hi, 'someone')}."
        )
        conn.execute(
            """
            INSERT INTO reconciliation_truces
                (day, mediator_id, a_id, b_id, grudge_drop, summary)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (day, int(mediator["id"]), lo, hi, abs(TRUCE_GRUDGE_DROP), summary),
        )
        try:
            from . import gossip
            gossip.ensure_gossip_schema(conn)
            conn.execute(
                """INSERT INTO gossip_items
                   (day, source_id, subject_id, sentiment, reach_count, trust_delta, summary)
                   VALUES (?, ?, ?, 'positive', 2, 2.0, ?)""",
                (day, lo, int(mediator["id"]), summary),
            )
        except Exception:
            pass
        emit(
            conn, day * TICKS_PER_DAY, "reconciliation_truce",
            a=lo, b=hi, importance=NOTABLE,
            mediator_id=int(mediator["id"]), summary=summary,
        )
        created += 1

    return {"held": created > 0, "truces": created}


def list_truces(conn: sqlite3.Connection, limit: int = 20) -> list[dict[str, Any]]:
    ensure_reconciliation_schema(conn)
    rows = conn.execute(
        """
        SELECT r.*,
               m.name AS mediator_name,
               a.name AS a_name,
               b.name AS b_name
        FROM reconciliation_truces r
        LEFT JOIN agents m ON m.id = r.mediator_id
        LEFT JOIN agents a ON a.id = r.a_id
        LEFT JOIN agents b ON b.id = r.b_id
        ORDER BY r.day DESC, r.id DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [dict(row) for row in rows]


def reconciliation_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    ensure_reconciliation_schema(conn)
    stats = conn.execute(
        """
        SELECT COUNT(*) AS total_truces,
               COALESCE(SUM(grudge_drop), 0.0) AS total_grudge_reduced
        FROM reconciliation_truces
        """
    ).fetchone()
    total_truces = int(stats["total_truces"]) if stats else 0
    hardship_flareups = 0
    try:
        frow = conn.execute(
            "SELECT COUNT(*) AS n FROM hardship_events WHERE kind = 'feud_flareup'"
        ).fetchone()
        if frow:
            hardship_flareups = int(frow["n"] or 0)
    except sqlite3.OperationalError:
        pass
    return {
        "total_truces": total_truces,
        "hardship_flareups": hardship_flareups,
        "peace_balance": total_truces - hardship_flareups,
        "total_grudge_reduced": round(float(stats["total_grudge_reduced"]), 1) if stats else 0.0,
        "recent": list_truces(conn, limit=15),
    }


def maybe_cross_clique_summit(conn: sqlite3.Connection, day: int) -> dict[str, Any]:
    """Cool up to 3 cross-clique grudge links for the hottest inter-clique rivalry."""
    ensure_reconciliation_schema(conn)
    try:
        rivalry = conn.execute(
            """
            SELECT clique_a_id, clique_b_id, avg_grudge
            FROM clique_rivalries
            WHERE day = (SELECT MAX(day) FROM clique_rivalries)
            ORDER BY avg_grudge DESC, grudge_edges DESC
            LIMIT 1
            """
        ).fetchone()
    except sqlite3.OperationalError:
        return {"held": False, "reason": "no_rivalries_table", "cooled": 0}
    if not rivalry:
        return {"held": False, "reason": "no_rivalry", "cooled": 0}

    ca, cb = int(rivalry["clique_a_id"]), int(rivalry["clique_b_id"])
    links = conn.execute(
        """
        SELECT t.a_id, t.b_id, t.grudge
        FROM trust_scores t
        JOIN clique_members ma ON ma.agent_id = t.a_id AND ma.clique_id IN (?, ?)
        JOIN clique_members mb ON mb.agent_id = t.b_id AND mb.clique_id IN (?, ?)
        WHERE ma.clique_id != mb.clique_id AND t.grudge >= 5.0
        ORDER BY t.grudge DESC
        LIMIT 3
        """,
        (ca, cb, ca, cb),
    ).fetchall()
    if not links:
        return {"held": False, "reason": "no_grudge_links", "cooled": 0}

    cooled = 0
    mediator = None
    for row in links:
        a_id, b_id = int(row["a_id"]), int(row["b_id"])
        med = _find_mediator(conn, a_id, b_id)
        if not med:
            continue
        mediator = med
        trust_ledger.adjust_trust(
            conn, a_id, b_id, day,
            trust_delta=4.0, grudge_delta=-6.0, reason="summit_truce",
        )
        cooled += 1

    if cooled == 0 or mediator is None:
        return {"held": False, "reason": "no_mediator", "cooled": 0}

    first_a, first_b = int(links[0]["a_id"]), int(links[0]["b_id"])
    summary = f"{mediator['name']} chaired a cross-clique summit cooling {cooled} grudge link(s)."
    conn.execute(
        """
        INSERT INTO reconciliation_truces (day, mediator_id, a_id, b_id, grudge_drop, summary)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (day, int(mediator["id"]), min(first_a, first_b), max(first_a, first_b), 6.0 * cooled, summary),
    )
    try:
        from . import gossip
        gossip.ensure_gossip_schema(conn)
        conn.execute(
            """INSERT INTO gossip_items
               (day, source_id, subject_id, sentiment, reach_count, trust_delta, summary)
               VALUES (?, ?, ?, 'positive', ?, 2.0, ?)""",
            (day, min(first_a, first_b), int(mediator["id"]), max(2, cooled), summary),
        )
    except Exception:
        pass
    emit(
        conn, day * TICKS_PER_DAY, "clique_summit_truce",
        a=first_a, b=first_b, importance=NOTABLE,
        mediator_id=int(mediator["id"]), cooled=cooled, summary=summary,
    )
    return {"held": True, "cooled": cooled, "summary": summary}


def daily_direct_apologies(conn: sqlite3.Connection, day: int) -> dict[str, Any]:
    """Allow up to 4 moderate grudges with positive underlying affinity to self-heal."""
    ensure_reconciliation_schema(conn)
    try:
        rows = conn.execute(
            """
            SELECT t.a_id, t.b_id, t.grudge, r.affinity
            FROM trust_scores t
            JOIN relationships r
              ON r.a_id = CASE WHEN t.a_id < t.b_id THEN t.a_id ELSE t.b_id END
             AND r.b_id = CASE WHEN t.a_id < t.b_id THEN t.b_id ELSE t.a_id END
            WHERE t.grudge >= 5.0 AND t.grudge < ?
              AND r.affinity >= 10.0
            ORDER BY r.affinity DESC, t.grudge ASC
            LIMIT 4
            """,
            (MIN_GRUDGE_FOR_TRUCE,),
        ).fetchall()
    except sqlite3.OperationalError:
        return {"held": False, "apologies": 0}

    count = 0
    for row in rows:
        a_id, b_id = int(row["a_id"]), int(row["b_id"])
        trust_ledger.adjust_trust(
            conn, a_id, b_id, day,
            trust_delta=3.0, grudge_delta=-5.0, reason="direct_apology",
        )
        names = {
            int(nr["id"]): str(nr["name"])
            for nr in conn.execute(
                "SELECT id, name FROM agents WHERE id IN (?, ?)", (a_id, b_id)
            ).fetchall()
        }
        summary = f"{names.get(b_id, 'Someone')} apologized directly to {names.get(a_id, 'a neighbor')}."
        conn.execute(
            """
            INSERT INTO reconciliation_truces (day, mediator_id, a_id, b_id, grudge_drop, summary)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (day, b_id, min(a_id, b_id), max(a_id, b_id), 5.0, summary),
        )
        try:
            from . import gossip
            gossip.ensure_gossip_schema(conn)
            conn.execute(
                """INSERT INTO gossip_items
                   (day, source_id, subject_id, sentiment, reach_count, trust_delta, summary)
                   VALUES (?, ?, ?, 'positive', 1, 1.0, ?)""",
                (day, a_id, b_id, summary),
            )
        except Exception:
            pass
        emit(
            conn, day * TICKS_PER_DAY, "direct_apology",
            a=b_id, b=a_id, importance=NOTABLE, summary=summary,
        )
        count += 1
    return {"held": count > 0, "apologies": count}
