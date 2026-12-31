"""Trust-Backed Loan Cosigning, Peace Bonds & Fragile-Tie Strain (v2.87, v5.40).

Connects existing relational detectors (`trust_hotspots`, `trust_mediators`,
`trust_fragile`) directly to core economic, judicial, and civic systems:
- ``loans`` (from ``banking.py``): trusted guarantors pay a strictly conserved
  bridge installment to rescue distressed loans from default.
- ``reconciliation_truces`` (from ``reconciliation.py``) & ``town_account``:
  mutually trusted mediators post a conserved good-faith peace bond into the
  town purse to cool escalating mutual feuds.
- ``trust_fragile``: high-trust / low-reliability ties suffer modest strain
  alerts so guarantees and confidence remain grounded in reliability.

All queries are SQLite-indexed and strictly bounded (O(1) RAM).
Money conservation is strict: every cent moved leaves one balance and enters
another (`agent_state.money_cents` <-> `agent_state.money_cents` or
`town_account.balance_cents`).
"""
from __future__ import annotations

import sqlite3
from typing import Any

from . import (
    economy,
    reconciliation,
    trust_fragile,
    trust_hotspots,
    trust_ledger,
    trust_mediators,
)
from .events import MINOR, NOTABLE, emit
from .memory import remember
from .timekeeper import TICKS_PER_DAY

MAX_LOAN_BACKINGS_PER_DAY = 2
MAX_PEACE_BONDS_PER_DAY = 2
MAX_STRAIN_ALERTS_PER_DAY = 2

MIN_GUARANTOR_CASH_CENTS = 100_000
MAX_BRIDGE_PAYMENT_CENTS = 25_000
MIN_MEDIATOR_CASH_CENTS = 50_000
PEACE_BOND_CENTS = 5_000

COOLDOWN_DAYS = 14
GUARANTOR_MIN_TRUST = 65.0
GUARANTOR_MIN_RELIABILITY = 55.0
PEACE_MIN_GRUDGE = 15.0
PEACE_MIN_MEDIATOR_TRUST = 60.0
STANDING_CAP = 100


def ensure_civic_guarantees_schema(conn: sqlite3.Connection) -> None:
    """Create the ``civic_guarantees`` table and supporting indexes if absent."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS civic_guarantees (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            day            INTEGER NOT NULL,
            kind           TEXT NOT NULL,
            guarantor_id   INTEGER NOT NULL REFERENCES agents(id),
            beneficiary_id INTEGER NOT NULL REFERENCES agents(id),
            counterparty_id INTEGER REFERENCES agents(id),
            loan_id        INTEGER,
            amount_cents   INTEGER NOT NULL DEFAULT 0,
            summary        TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_civic_guarantees_day "
        "ON civic_guarantees(day DESC)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_civic_guarantees_actor "
        "ON civic_guarantees(kind, guarantor_id, beneficiary_id, day DESC)"
    )


def _has_recent(
    conn: sqlite3.Connection,
    kind: str,
    guarantor_id: int,
    beneficiary_id: int,
    day: int,
    cooldown_days: int = COOLDOWN_DAYS,
) -> bool:
    row = conn.execute(
        """
        SELECT 1 FROM civic_guarantees
        WHERE kind = ? AND guarantor_id = ? AND beneficiary_id = ?
          AND day >= ?
        LIMIT 1
        """,
        (kind, guarantor_id, beneficiary_id, day - cooldown_days),
    ).fetchone()
    return row is not None


def _warm_relationship(
    conn: sqlite3.Connection,
    a_id: int,
    b_id: int,
    tick: int,
    aff_delta: float,
    fam_delta: float = 4.0,
) -> None:
    lo, hi = min(a_id, b_id), max(a_id, b_id)
    conn.execute(
        """
        INSERT INTO relationships(
            a_id, b_id, familiarity, affinity, romance,
            label, interactions, last_met_tick
        )
        VALUES(?, ?, ?, ?, 0.0, 'friend', 1, ?)
        ON CONFLICT(a_id, b_id) DO UPDATE SET
            familiarity = MAX(0.0, MIN(100.0, relationships.familiarity + ?)),
            affinity = MAX(-100.0, MIN(100.0, relationships.affinity + ?)),
            interactions = relationships.interactions + 1,
            last_met_tick = excluded.last_met_tick
        """,
        (lo, hi, max(0.0, fam_delta), aff_delta, tick, fam_delta, aff_delta),
    )


def _cosign_distressed_loans(
    conn: sqlite3.Connection,
    day: int,
    tick: int,
) -> tuple[int, int]:
    """Rescue up to ``MAX_LOAN_BACKINGS_PER_DAY`` distressed loans via trusted guarantors."""
    try:
        distressed = conn.execute(
            """
            SELECT l.id, l.lender_id, l.borrower_id, l.remaining_cents,
                   l.weekly_payment_cents, l.missed_weeks,
                   b.name AS borrower_name, le.name AS lender_name
            FROM loans l
            JOIN agents b ON b.id = l.borrower_id AND b.alive = 1
            JOIN agents le ON le.id = l.lender_id AND le.alive = 1
            WHERE l.status = 'active'
              AND l.missed_weeks >= 1
              AND l.remaining_cents > 0
            ORDER BY l.missed_weeks DESC, l.remaining_cents DESC, l.id ASC
            LIMIT 8
            """
        ).fetchall()
    except sqlite3.OperationalError:
        return 0, 0

    rescued = 0
    total_cents = 0

    for loan in distressed:
        if rescued >= MAX_LOAN_BACKINGS_PER_DAY:
            break
        loan_id = int(loan["id"])
        lender_id = int(loan["lender_id"])
        borrower_id = int(loan["borrower_id"])
        remaining = int(loan["remaining_cents"])
        weekly_due = max(1, int(loan["weekly_payment_cents"]))

        candidates = conn.execute(
            """
            SELECT g.id, g.name, st.money_cents, t.trust, t.reliability
            FROM trust_scores t
            JOIN agents g ON g.id = t.a_id AND g.alive = 1 AND g.is_child = 0
            JOIN agent_state st ON st.agent_id = g.id
            WHERE t.b_id = ?
              AND g.id NOT IN (?, ?)
              AND t.trust >= ?
              AND t.reliability >= ?
              AND st.money_cents >= ?
            ORDER BY (t.trust + t.reliability) DESC, st.money_cents DESC, g.id ASC
            LIMIT 5
            """,
            (
                borrower_id,
                borrower_id,
                lender_id,
                GUARANTOR_MIN_TRUST,
                GUARANTOR_MIN_RELIABILITY,
                MIN_GUARANTOR_CASH_CENTS,
            ),
        ).fetchall()

        chosen = None
        for cand in candidates:
            gid = int(cand["id"])
            if not _has_recent(conn, "loan_cosign", gid, borrower_id, day):
                chosen = cand
                break
        if chosen is None:
            continue

        gid = int(chosen["id"])
        g_name = str(chosen["name"])
        g_cash = int(chosen["money_cents"])
        pay = min(weekly_due, remaining, g_cash // 4, MAX_BRIDGE_PAYMENT_CENTS)
        if pay <= 0:
            continue

        # Strictly conserve money: guarantor -> lender
        conn.execute(
            "UPDATE agent_state SET money_cents = money_cents - ? WHERE agent_id = ?",
            (pay, gid),
        )
        conn.execute(
            "UPDATE agent_state SET money_cents = money_cents + ? WHERE agent_id = ?",
            (pay, lender_id),
        )

        new_remaining = remaining - pay
        new_missed = max(0, int(loan["missed_weeks"]) - 1)
        if new_remaining <= 0:
            conn.execute(
                """
                UPDATE loans
                SET remaining_cents = 0, missed_weeks = 0,
                    status = 'paid', closed_tick = ?
                WHERE id = ?
                """,
                (tick, loan_id),
            )
        else:
            conn.execute(
                """
                UPDATE loans
                SET remaining_cents = ?, missed_weeks = ?
                WHERE id = ?
                """,
                (new_remaining, new_missed, loan_id),
            )

        # Boost trust & reliability across the triangle
        trust_ledger.adjust_trust(
            conn, borrower_id, gid, day=day,
            trust_delta=5.0, reliability_delta=4.0, reason="loan_cosigned",
        )
        trust_ledger.adjust_trust(
            conn, lender_id, gid, day=day,
            trust_delta=3.0, reliability_delta=4.0, reason="loan_cosigned",
        )
        trust_ledger.adjust_trust(
            conn, gid, borrower_id, day=day,
            trust_delta=1.0, reliability_delta=1.0, reason="loan_cosigned",
        )
        _warm_relationship(conn, gid, borrower_id, tick, aff_delta=6.0)
        _warm_relationship(conn, gid, lender_id, tick, aff_delta=4.0)

        # Small bounded civic standing reward for preventing default
        conn.execute(
            """
            UPDATE agents
            SET standing = MIN(?, COALESCE(standing, 0) + 1)
            WHERE id = ?
            """,
            (STANDING_CAP, gid),
        )

        b_name = str(loan["borrower_name"])
        l_name = str(loan["lender_name"])
        summary = (
            f"{g_name} backed ${pay / 100:.2f} on {b_name}'s loan from {l_name}, "
            f"preventing default"
        )
        conn.execute(
            """
            INSERT INTO civic_guarantees(
                day, kind, guarantor_id, beneficiary_id,
                counterparty_id, loan_id, amount_cents, summary
            ) VALUES (?, 'loan_cosign', ?, ?, ?, ?, ?, ?)
            """,
            (day, gid, borrower_id, lender_id, loan_id, pay, summary),
        )
        try:
            from . import gossip
            gossip.ensure_gossip_schema(conn)
            conn.execute(
                """INSERT INTO gossip_items
                   (day, source_id, subject_id, sentiment, reach_count, trust_delta, summary)
                   VALUES (?, ?, ?, 'positive', 2, 2.0, ?)""",
                (day, borrower_id, gid, summary),
            )
        except Exception:
            pass
        remember(
            conn, borrower_id, tick, text=summary,
            kind="civic_guarantee", importance=3,
        )
        emit(
            conn, tick, "town_event", a=gid, b=borrower_id,
            importance=NOTABLE, text=f"Loan guarantee: {summary}.",
            tag="civic_guarantee", loan_id=loan_id, amount_cents=pay,
            lender_id=lender_id,
        )
        rescued += 1
        total_cents += pay

    return rescued, total_cents


def _post_feud_peace_bonds(
    conn: sqlite3.Connection,
    day: int,
    tick: int,
) -> tuple[int, int]:
    """Post conserved good-faith peace bonds via mutually trusted mediators."""
    hotspots = trust_hotspots.feud_hotspots(
        conn, limit=8, min_grudge=PEACE_MIN_GRUDGE
    )
    if not hotspots:
        return 0, 0

    reconciliation.ensure_reconciliation_schema(conn)
    bonds_posted = 0
    total_cents = 0
    seen_pairs: set[tuple[int, int]] = set()

    for spot in hotspots:
        if bonds_posted >= MAX_PEACE_BONDS_PER_DAY:
            break
        a_id = int(spot["a_id"])
        b_id = int(spot["b_id"])
        pair = (min(a_id, b_id), max(a_id, b_id))
        if pair in seen_pairs:
            continue
        seen_pairs.add(pair)

        mediators = trust_mediators.find_mediators(
            conn, a_id, b_id, limit=4, min_trust=PEACE_MIN_MEDIATOR_TRUST
        )
        chosen = None
        for med in mediators:
            mid = int(med["agent_id"])
            row = conn.execute(
                """
                SELECT a.id, a.name, st.money_cents
                FROM agents a
                JOIN agent_state st ON st.agent_id = a.id
                WHERE a.id = ? AND a.alive = 1 AND a.is_child = 0
                  AND st.money_cents >= ?
                """,
                (mid, MIN_MEDIATOR_CASH_CENTS),
            ).fetchone()
            if row and not _has_recent(conn, "peace_bond", mid, pair[0], day):
                chosen = row
                break
        if chosen is None:
            continue

        mid = int(chosen["id"])
        m_name = str(chosen["name"])
        a_name = str(spot["a_name"])
        b_name = str(spot["b_name"])

        # Strictly conserve money: mediator -> town_account escrow purse
        conn.execute(
            "UPDATE agent_state SET money_cents = money_cents - ? WHERE agent_id = ?",
            (PEACE_BOND_CENTS, mid),
        )
        economy.town_credit(conn, PEACE_BOND_CENTS)

        grudge_drop = -12.0
        for x, y in ((a_id, b_id), (b_id, a_id)):
            trust_ledger.adjust_trust(
                conn, x, y, day=day,
                trust_delta=6.0, reliability_delta=4.0,
                grudge_delta=grudge_drop, reason="peace_bond_truce",
            )
            trust_ledger.adjust_trust(
                conn, x, mid, day=day,
                trust_delta=3.0, reliability_delta=2.0,
                reason="peace_bond_mediator",
            )
        _warm_relationship(conn, a_id, b_id, tick, aff_delta=8.0, fam_delta=3.0)

        summary = (
            f"{m_name} posted a ${PEACE_BOND_CENTS / 100:.2f} peace bond "
            f"to cool the feud between {a_name} and {b_name}"
        )
        conn.execute(
            """
            INSERT INTO reconciliation_truces(
                day, mediator_id, a_id, b_id, grudge_drop, summary
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (day, mid, pair[0], pair[1], abs(grudge_drop), summary),
        )
        conn.execute(
            """
            INSERT INTO civic_guarantees(
                day, kind, guarantor_id, beneficiary_id,
                counterparty_id, loan_id, amount_cents, summary
            ) VALUES (?, 'peace_bond', ?, ?, ?, NULL, ?, ?)
            """,
            (day, mid, pair[0], pair[1], PEACE_BOND_CENTS, summary),
        )
        try:
            from . import gossip
            gossip.ensure_gossip_schema(conn)
            conn.execute(
                """INSERT INTO gossip_items
                   (day, source_id, subject_id, sentiment, reach_count, trust_delta, summary)
                   VALUES (?, ?, ?, 'positive', 2, 2.5, ?)""",
                (day, pair[0], mid, summary),
            )
        except Exception:
            pass
        emit(
            conn, tick, "town_event", a=mid, b=a_id,
            importance=NOTABLE, text=f"Peace bond posted: {summary}.",
            tag="peace_bond", counterparty_id=b_id,
            amount_cents=PEACE_BOND_CENTS, grudge_drop=abs(grudge_drop),
        )
        bonds_posted += 1
        total_cents += PEACE_BOND_CENTS

    return bonds_posted, total_cents


def _flag_fragile_backing_strain(
    conn: sqlite3.Connection,
    day: int,
    tick: int,
) -> int:
    """Apply mild confidence strain to high-trust / low-reliability fragile ties."""
    fragile = trust_fragile.fragile_ties(
        conn, limit=6, min_trust=60.0, max_reliability=45.0
    )
    alerts = 0
    for tie in fragile:
        if alerts >= MAX_STRAIN_ALERTS_PER_DAY:
            break
        a_id = int(tie["a_id"])
        b_id = int(tie["b_id"])
        if _has_recent(conn, "fragile_strain", a_id, b_id, day):
            continue
        a_name = str(tie["a_name"])
        b_name = str(tie["b_name"])

        trust_ledger.adjust_trust(
            conn, a_id, b_id, day=day,
            trust_delta=-2.0, reliability_delta=0.0,
            grudge_delta=1.5, reason="fragile_backing_strain",
        )
        summary = (
            f"{a_name}'s confidence in {b_name} strained "
            f"(trust {tie['trust']:.1f} vs reliability {tie['reliability']:.1f})"
        )
        conn.execute(
            """
            INSERT INTO civic_guarantees(
                day, kind, guarantor_id, beneficiary_id,
                counterparty_id, loan_id, amount_cents, summary
            ) VALUES (?, 'fragile_strain', ?, ?, NULL, NULL, 0, ?)
            """,
            (day, a_id, b_id, summary),
        )
        emit(
            conn, tick, "town_event", a=a_id, b=b_id,
            importance=MINOR, text=f"Trust strain: {summary}.",
            tag="fragile_strain",
        )
        alerts += 1

    return alerts


def daily_civic_guarantees(
    conn: sqlite3.Connection,
    day: int,
    tick: int | None = None,
    seed: str = "",
) -> dict[str, Any]:
    """Run the daily bounded civic guarantees pass."""
    del seed  # deterministic from SQLite state
    ensure_civic_guarantees_schema(conn)
    eff_tick = int(tick) if tick is not None else int(day) * TICKS_PER_DAY

    loans_rescued, loan_cents = _cosign_distressed_loans(conn, int(day), eff_tick)
    peace_bonds, peace_cents = _post_feud_peace_bonds(conn, int(day), eff_tick)
    strain_alerts = _flag_fragile_backing_strain(conn, int(day), eff_tick)

    return {
        "loans_rescued": loans_rescued,
        "loan_backed_cents": loan_cents,
        "peace_bonds_posted": peace_bonds,
        "peace_bond_cents": peace_cents,
        "strain_alerts": strain_alerts,
        "total_moved_cents": loan_cents + peace_cents,
    }


def recent_guarantees(
    conn: sqlite3.Connection,
    *,
    limit: int = 20,
    kind: str | None = None,
) -> list[dict[str, Any]]:
    """Return recent ``civic_guarantees`` entries joined with resident names."""
    ensure_civic_guarantees_schema(conn)
    lim = max(1, min(int(limit), 50))
    params: list[Any] = []
    where = ""
    if kind:
        where = "WHERE g.kind = ?"
        params.append(str(kind))
    params.append(lim)
    rows = conn.execute(
        f"""
        SELECT g.id, g.day, g.kind, g.guarantor_id, a.name AS guarantor_name,
               g.beneficiary_id, b.name AS beneficiary_name,
               g.counterparty_id, c.name AS counterparty_name,
               g.loan_id, g.amount_cents, g.summary
        FROM civic_guarantees g
        JOIN agents a ON a.id = g.guarantor_id
        JOIN agents b ON b.id = g.beneficiary_id
        LEFT JOIN agents c ON c.id = g.counterparty_id
        {where}
        ORDER BY g.day DESC, g.id DESC
        LIMIT ?
        """,
        params,
    ).fetchall()
    return [dict(r) for r in rows]


def guarantees_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    """Return aggregate counts and totals for ``civic_guarantees``."""
    ensure_civic_guarantees_schema(conn)
    row = conn.execute(
        """
        SELECT
            COUNT(*) AS total_events,
            COALESCE(SUM(CASE WHEN kind = 'loan_cosign' THEN 1 ELSE 0 END), 0) AS loans_rescued,
            COALESCE(SUM(CASE WHEN kind = 'peace_bond' THEN 1 ELSE 0 END), 0) AS peace_bonds_posted,
            COALESCE(SUM(CASE WHEN kind = 'fragile_strain' THEN 1 ELSE 0 END), 0) AS strain_alerts,
            COALESCE(SUM(amount_cents), 0) AS total_backed_cents
        FROM civic_guarantees
        """
    ).fetchone()
    return {
        "total_events": int(row["total_events"]),
        "loans_rescued": int(row["loans_rescued"]),
        "peace_bonds_posted": int(row["peace_bonds_posted"]),
        "strain_alerts": int(row["strain_alerts"]),
        "total_backed_cents": int(row["total_backed_cents"]),
    }


def guarantees_headline(conn: sqlite3.Connection) -> str | None:
    """Return a concise observer headline summarizing civic guarantees backing."""
    s = guarantees_summary(conn)
    if s["total_events"] == 0:
        return None
    dollars = s["total_backed_cents"] / 100.0
    return (
        f"Civic backing: {s['loans_rescued']} loan(s) rescued, "
        f"{s['peace_bonds_posted']} peace bond(s), {s['strain_alerts']} strain alert(s) "
        f"(${dollars:.2f} backed)."
    )
