"""Compound Hardship & Town Friction Engine (v3.43, v5.39).

Turns regional supply shocks, utility brownouts, severe weather, and tight
household wallets into observable social drama—bounded, SQLite-first,
deterministic, and strictly money-conserved:

1. **Supply-Shock Price Squeeze & Panic Grumbling** (`price_squeeze`):
   When `outside_world_log.price_multiplier >= 1.12` or `utility_days` reports
   a `brownout`, up to 2 lowest-wallet living adults suffer added `stress`
   (+6.0) and lost `fun` (-4.0), and a negative `gossip_items` entry spreads
   blaming a town steward or rival.
2. **Hardship Feud Flare-Up** (`feud_flareup`):
   During active hardship conditions (severe weather, brownout, or halted
   freight), the hottest existing rivalry from `trust_hotspots.feud_hotspots`
   (grudge >= 10.0) flares up on both sides via `trust_ledger.adjust_trust`.
3. **Neighbor Pantry Split** (`pantry_split`):
   A wealthy neighbor (`money_cents >= 100000`) with `trust >= 60.0` toward a
   struggling adult (`money_cents < 25000`) shares a strictly conserved
   `2500` cents ($25.00), easing the recipient's stress (-5.0) and lifting
   mutual trust (+3.0).

All queries use indexed SQLite tables with strict `LIMIT` bounds (O(1) RAM).
"""
from __future__ import annotations

import sqlite3
from typing import Any

from . import events, gossip, memory, trust_hotspots, trust_ledger
from .rng import rng_for

PRICE_SQUEEZE_THRESHOLD = 1.12
SQUEEZE_COOLDOWN_DAYS = 7
FLAREUP_COOLDOWN_DAYS = 7
PANTRY_COOLDOWN_DAYS = 7
PANTRY_GIVER_MIN_CENTS = 100000
PANTRY_NEEDY_MAX_CENTS = 25000
PANTRY_MIN_TRUST = 60.0
PANTRY_TRANSFER_CENTS = 2500


def ensure_hardship_schema(conn: sqlite3.Connection) -> None:
    """Create the indexed `hardship_events` ledger table if missing."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS hardship_events (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            day          INTEGER NOT NULL,
            kind         TEXT NOT NULL,
            a_id         INTEGER REFERENCES agents(id),
            b_id         INTEGER REFERENCES agents(id),
            amount_cents INTEGER NOT NULL DEFAULT 0,
            trigger      TEXT NOT NULL DEFAULT '',
            summary      TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_hardship_events_day ON hardship_events(day DESC)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_hardship_events_kind_day ON hardship_events(kind, day DESC)"
    )
    trust_ledger.ensure_trust_schema(conn)
    gossip.ensure_gossip_schema(conn)


def _table_exists(conn: sqlite3.Connection, table: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
        (table,),
    ).fetchone()
    return row is not None


def _on_cooldown(conn: sqlite3.Connection, kind: str, day: int, cooldown_days: int) -> bool:
    row = conn.execute(
        """
        SELECT 1 FROM hardship_events
        WHERE kind = ? AND day > ? AND day <= ?
        LIMIT 1
        """,
        (kind, day - cooldown_days, day),
    ).fetchone()
    return row is not None


def _active_triggers(conn: sqlite3.Connection, day: int) -> dict[str, Any]:
    """Read the latest regional and utility conditions for hardship checks."""
    price_mult = 1.0
    weather_severity = 0
    freight_status = "on_time"
    if _table_exists(conn, "outside_world_log"):
        ow = conn.execute(
            """
            SELECT price_multiplier, weather_severity, freight_status
            FROM outside_world_log
            WHERE day <= ?
            ORDER BY day DESC
            LIMIT 1
            """,
            (day,),
        ).fetchone()
        if ow:
            price_mult = float(ow["price_multiplier"] or 1.0)
            weather_severity = int(ow["weather_severity"] or 0)
            freight_status = str(ow["freight_status"] or "on_time")

    grid_status = "normal"
    if _table_exists(conn, "utility_days"):
        ud = conn.execute(
            """
            SELECT grid_status
            FROM utility_days
            WHERE day <= ?
            ORDER BY day DESC
            LIMIT 1
            """,
            (day,),
        ).fetchone()
        if ud:
            grid_status = str(ud["grid_status"] or "normal")

    squeeze_reason = ""
    if price_mult >= PRICE_SQUEEZE_THRESHOLD:
        squeeze_reason = f"price_multiplier={price_mult:.2f}"
    elif grid_status == "brownout":
        squeeze_reason = "brownout"

    severe_reason = ""
    if grid_status == "brownout":
        severe_reason = "brownout"
    elif freight_status == "halted":
        severe_reason = "halted_freight"
    elif weather_severity >= 2:
        severe_reason = f"severe_weather_{weather_severity}"

    return {
        "price_multiplier": price_mult,
        "weather_severity": weather_severity,
        "freight_status": freight_status,
        "grid_status": grid_status,
        "squeeze_reason": squeeze_reason,
        "severe_reason": severe_reason,
    }


def _pick_scapegoat(
    conn: sqlite3.Connection,
    exclude_ids: set[int],
    rng: Any,
) -> tuple[int, str] | None:
    """Pick a living adult (steward or rival) to absorb panic grumbling."""
    placeholders = ",".join("?" for _ in exclude_ids) if exclude_ids else "0"
    params: list[Any] = list(exclude_ids)
    rows = conn.execute(
        f"""
        SELECT a.id, a.name
        FROM agents a
        LEFT JOIN agent_state s ON s.agent_id = a.id
        WHERE a.alive = 1 AND a.age >= 18 AND a.id NOT IN ({placeholders})
        ORDER BY COALESCE(s.money_cents, 0) DESC, a.id ASC
        LIMIT 5
        """,
        params,
    ).fetchall()
    if not rows:
        return None
    pick = rng.choice(rows)
    return int(pick["id"]), str(pick["name"])



def _primary_clique_id(conn: sqlite3.Connection, agent_id: int) -> int | None:
    if not _table_exists(conn, "clique_members"):
        return None
    row = conn.execute(
        "SELECT clique_id FROM clique_members WHERE agent_id = ? ORDER BY clique_id DESC LIMIT 1",
        (agent_id,),
    ).fetchone()
    return int(row["clique_id"]) if row else None


def _clique_peers(
    conn: sqlite3.Connection,
    clique_id: int | None,
    exclude_ids: set[int],
    limit: int = 3,
) -> list[int]:
    if clique_id is None or not _table_exists(conn, "clique_members"):
        return []
    placeholders = ",".join("?" for _ in exclude_ids) if exclude_ids else "0"
    params: list[Any] = [clique_id, *exclude_ids, max(1, min(int(limit), 5))]
    rows = conn.execute(
        f"""
        SELECT cm.agent_id
        FROM clique_members cm
        JOIN agents a ON a.id = cm.agent_id
        WHERE cm.clique_id = ? AND a.alive = 1 AND cm.agent_id NOT IN ({placeholders})
        ORDER BY cm.agent_id ASC
        LIMIT ?
        """,
        params,
    ).fetchall()
    return [int(r["agent_id"]) for r in rows]


def daily_hardship_events(
    conn: sqlite3.Connection,
    day: int,
    tick: int,
    seed: str,
) -> dict[str, Any]:
    """Run daily compound hardship checks and record resulting town friction."""
    ensure_hardship_schema(conn)
    rng = rng_for(seed, "hardship_events", day)
    triggers = _active_triggers(conn, day)
    stats: dict[str, Any] = {
        "day": day,
        "price_squeeze": 0,
        "feud_flareup": 0,
        "pantry_split": 0,
        "transferred_cents": 0,
        "trigger": triggers["squeeze_reason"] or triggers["severe_reason"] or "none",
    }

    # 1. Supply-Shock Price Squeeze & Panic Grumbling
    if triggers["squeeze_reason"] and not _on_cooldown(
        conn, "price_squeeze", day, SQUEEZE_COOLDOWN_DAYS
    ):
        needy = conn.execute(
            """
            SELECT a.id, a.name, s.stress, s.fun, s.money_cents
            FROM agents a
            JOIN agent_state s ON s.agent_id = a.id
            WHERE a.alive = 1 AND a.age >= 18
            ORDER BY s.money_cents ASC, a.id ASC
            LIMIT 2
            """
        ).fetchall()
        if needy:
            needy_ids = {int(r["id"]) for r in needy}
            goat = _pick_scapegoat(conn, needy_ids, rng)
            for row in needy:
                aid = int(row["id"])
                new_stress = min(100.0, float(row["stress"]) + 6.0)
                new_fun = max(0.0, float(row["fun"]) - 4.0)
                conn.execute(
                    "UPDATE agent_state SET stress = ?, fun = ? WHERE agent_id = ?",
                    (new_stress, new_fun, aid),
                )
            speaker_id = int(needy[0]["id"])
            speaker_name = str(needy[0]["name"])
            subject_id = goat[0] if goat else speaker_id
            subject_name = goat[1] if goat else speaker_name
            summary = (
                f"{speaker_name} grumbled about rising hardship "
                f"({triggers['squeeze_reason']}), blaming {subject_name}"
            )
            if goat:
                clique_id = _primary_clique_id(conn, speaker_id)
                peers = _clique_peers(conn, clique_id, {speaker_id, subject_id}, limit=3)
                for peer_id in peers:
                    trust_ledger.adjust_trust(
                        conn,
                        peer_id,
                        subject_id,
                        day,
                        trust_delta=-1.0,
                        grudge_delta=1.0,
                        reason="hardship_gossip",
                    )
                conn.execute(
                    """
                    INSERT INTO gossip_items
                        (day, source_id, subject_id, clique_id, sentiment, reach_count, trust_delta, summary)
                    VALUES (?, ?, ?, ?, 'negative', ?, -2.0, ?)
                    """,
                    (day, speaker_id, subject_id, clique_id, 1 + len(peers), summary[:200]),
                )
                trust_ledger.adjust_trust(
                    conn,
                    speaker_id,
                    subject_id,
                    day,
                    trust_delta=-2.0,
                    grudge_delta=2.0,
                    reason="hardship_price_squeeze",
                )
            conn.execute(
                """
                INSERT INTO hardship_events
                    (day, kind, a_id, b_id, amount_cents, trigger, summary)
                VALUES (?, 'price_squeeze', ?, ?, 0, ?, ?)
                """,
                (day, speaker_id, subject_id, triggers["squeeze_reason"], summary[:220]),
            )
            events.emit(
                conn,
                tick,
                "town_event",
                a=speaker_id,
                b=subject_id,
                importance=events.NOTABLE,
                text=summary,
                tag="hardship",
                hardship_kind="price_squeeze",
                trigger=triggers["squeeze_reason"],
            )
            memory.remember(
                conn,
                speaker_id,
                tick,
                f"Felt squeezed by {triggers['squeeze_reason']} and complained about {subject_name}.",
                kind="event",
                importance=events.NOTABLE,
            )
            stats["price_squeeze"] = 1

    # 2. Hardship Feud Flare-Up
    if triggers["severe_reason"] and not _on_cooldown(
        conn, "feud_flareup", day, FLAREUP_COOLDOWN_DAYS
    ):
        hotspots = trust_hotspots.feud_hotspots(conn, limit=3, min_grudge=10.0)
        if hotspots:
            pair = hotspots[0]
            aid, bid = pair["a_id"], pair["b_id"]
            trust_ledger.adjust_trust(
                conn, aid, bid, day, trust_delta=-2.0, grudge_delta=3.0, reason="hardship_flareup"
            )
            trust_ledger.adjust_trust(
                conn, bid, aid, day, trust_delta=-2.0, grudge_delta=3.0, reason="hardship_flareup"
            )
            summary = (
                f"Old feud flared between {pair['a_name']} and {pair['b_name']} "
                f"during {triggers['severe_reason']}"
            )
            conn.execute(
                """
                INSERT INTO hardship_events
                    (day, kind, a_id, b_id, amount_cents, trigger, summary)
                VALUES (?, 'feud_flareup', ?, ?, 0, ?, ?)
                """,
                (day, aid, bid, triggers["severe_reason"], summary[:220]),
            )
            events.emit(
                conn,
                tick,
                "town_event",
                a=aid,
                b=bid,
                importance=events.NOTABLE,
                text=summary,
                tag="hardship_flareup",
                hardship_kind="feud_flareup",
                trigger=triggers["severe_reason"],
            )
            memory.remember(
                conn,
                aid,
                tick,
                f"Flared up against {pair['b_name']} during {triggers['severe_reason']}.",
                kind="event",
                importance=events.NOTABLE,
            )
            stats["feud_flareup"] = 1

    # 3. Neighbor Pantry Split (strictly conserved $25.00 transfer)
    if not _on_cooldown(conn, "pantry_split", day, PANTRY_COOLDOWN_DAYS):
        match = conn.execute(
            """
            SELECT
                g.id AS giver_id,
                g.name AS giver_name,
                n.id AS needy_id,
                n.name AS needy_name,
                gs.money_cents AS giver_cents,
                ns.money_cents AS needy_cents,
                ns.stress AS needy_stress
            FROM trust_scores t
            JOIN agents g ON g.id = t.a_id
            JOIN agents n ON n.id = t.b_id
            JOIN agent_state gs ON gs.agent_id = g.id
            JOIN agent_state ns ON ns.agent_id = n.id
            WHERE g.alive = 1 AND n.alive = 1
              AND g.age >= 18 AND n.age >= 18
              AND g.id != n.id
              AND gs.money_cents >= ?
              AND ns.money_cents < ?
              AND t.trust >= ?
            ORDER BY t.trust DESC, gs.money_cents DESC, ns.money_cents ASC
            LIMIT 1
            """,
            (PANTRY_GIVER_MIN_CENTS, PANTRY_NEEDY_MAX_CENTS, PANTRY_MIN_TRUST),
        ).fetchone()
        if match:
            gid = int(match["giver_id"])
            nid = int(match["needy_id"])
            gname = str(match["giver_name"])
            nname = str(match["needy_name"])
            # Strictly conserved transfer: debit giver, credit needy by exact PANTRY_TRANSFER_CENTS
            conn.execute(
                "UPDATE agent_state SET money_cents = money_cents - ? WHERE agent_id = ?",
                (PANTRY_TRANSFER_CENTS, gid),
            )
            new_stress = max(0.0, float(match["needy_stress"]) - 5.0)
            conn.execute(
                "UPDATE agent_state SET money_cents = money_cents + ?, stress = ? WHERE agent_id = ?",
                (PANTRY_TRANSFER_CENTS, new_stress, nid),
            )
            trust_ledger.adjust_trust(
                conn, nid, gid, day, trust_delta=3.0, reliability_delta=1.5, reason="pantry_split"
            )
            p_clique_id = _primary_clique_id(conn, nid)
            p_peers = _clique_peers(conn, p_clique_id, {gid, nid}, limit=3)
            for peer_id in p_peers:
                trust_ledger.adjust_trust(
                    conn,
                    peer_id,
                    gid,
                    day,
                    trust_delta=1.0,
                    reliability_delta=0.5,
                    reason="pantry_praise",
                )
            conn.execute(
                """
                INSERT INTO gossip_items
                    (day, source_id, subject_id, clique_id, sentiment, reach_count, trust_delta, summary)
                VALUES (?, ?, ?, ?, 'positive', ?, 1.5, ?)
                """,
                (day, nid, gid, p_clique_id, 1 + len(p_peers), f"{gname} helped {nname} with groceries"[:200]),
            )
            summary = (
                f"{gname} quietly split groceries (${PANTRY_TRANSFER_CENTS / 100:.2f}) "
                f"with struggling neighbor {nname}"
            )
            conn.execute(
                """
                INSERT INTO hardship_events
                    (day, kind, a_id, b_id, amount_cents, trigger, summary)
                VALUES (?, 'pantry_split', ?, ?, ?, 'low_wallet', ?)
                """,
                (day, gid, nid, PANTRY_TRANSFER_CENTS, summary[:220]),
            )
            events.emit(
                conn,
                tick,
                "town_event",
                a=gid,
                b=nid,
                importance=events.NOTABLE,
                text=summary,
                tag="pantry_split",
                hardship_kind="pantry_split",
                amount_cents=PANTRY_TRANSFER_CENTS,
            )
            memory.remember(
                conn,
                nid,
                tick,
                f"{gname} shared ${PANTRY_TRANSFER_CENTS / 100:.2f} in groceries when money was tight.",
                kind="event",
                importance=events.NOTABLE,
            )
            stats["pantry_split"] = 1
            stats["transferred_cents"] = PANTRY_TRANSFER_CENTS

    return stats


def hardship_status(conn: sqlite3.Connection, *, limit: int = 15) -> dict[str, Any]:
    """Return a bounded summary of recent hardship events and counts."""
    ensure_hardship_schema(conn)
    lim = max(1, min(int(limit), 50))
    counts_row = conn.execute(
        """
        SELECT
            COUNT(*) AS total,
            SUM(CASE WHEN kind = 'price_squeeze' THEN 1 ELSE 0 END) AS price_squeezes,
            SUM(CASE WHEN kind = 'feud_flareup' THEN 1 ELSE 0 END) AS feud_flareups,
            SUM(CASE WHEN kind = 'pantry_split' THEN 1 ELSE 0 END) AS pantry_splits,
            COALESCE(SUM(amount_cents), 0) AS total_shared_cents
        FROM hardship_events
        """
    ).fetchone()
    rows = conn.execute(
        """
        SELECT id, day, kind, a_id, b_id, amount_cents, trigger, summary
        FROM hardship_events
        ORDER BY day DESC, id DESC
        LIMIT ?
        """,
        (lim,),
    ).fetchall()
    return {
        "total": int(counts_row["total"] or 0) if counts_row else 0,
        "price_squeezes": int(counts_row["price_squeezes"] or 0) if counts_row else 0,
        "feud_flareups": int(counts_row["feud_flareups"] or 0) if counts_row else 0,
        "pantry_splits": int(counts_row["pantry_splits"] or 0) if counts_row else 0,
        "total_shared_cents": int(counts_row["total_shared_cents"] or 0) if counts_row else 0,
        "recent": [
            {
                "id": int(r["id"]),
                "day": int(r["day"]),
                "kind": str(r["kind"]),
                "a_id": int(r["a_id"]) if r["a_id"] is not None else None,
                "b_id": int(r["b_id"]) if r["b_id"] is not None else None,
                "amount_cents": int(r["amount_cents"]),
                "trigger": str(r["trigger"]),
                "summary": str(r["summary"]),
            }
            for r in rows
        ],
    }


def hardship_headline(conn: sqlite3.Connection, *, limit: int = 15) -> str | None:
    """Return a concise observer headline summarizing recorded hardship events."""
    st = hardship_status(conn, limit=limit)
    if st["total"] == 0:
        return None
    shared_dollars = st["total_shared_cents"] / 100.0
    return (
        f"Hardship ledger: {st['total']} event(s) "
        f"({st['price_squeezes']} squeeze, {st['feud_flareups']} flare-up, "
        f"{st['pantry_splits']} pantry split; ${shared_dollars:.2f} shared)."
    )
