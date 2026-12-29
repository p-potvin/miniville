"""Cross-system tests for loan defaults -> trust/gossip, hardship -> growth & reconciliation peace balance (v3.55-v3.58)."""
from __future__ import annotations

from miniville import (
    banking,
    db as dbmod,
    growth,
    hardship_events,
    reconciliation,
    trust_ledger,
)


def _seed_pair(conn):
    for aid, name, cents in ((1, "LenderAda", 200000), (2, "BorrowerBo", 0)):
        conn.execute(
            "INSERT INTO agents(id, name, age, sex, alive, is_child, standing) "
            "VALUES (?, ?, 35, 'F', 1, 0, 5)",
            (aid, name),
        )
        conn.execute(
            "INSERT OR REPLACE INTO agent_state(agent_id, money_cents) VALUES (?, ?)",
            (aid, cents),
        )


def test_loan_default_scars_trust_and_sparks_negative_gossip(tmp_path):
    p = tmp_path / "bank_def.db"
    conn = dbmod.connect(p)
    _seed_pair(conn)
    trust_ledger.ensure_trust_schema(conn)
    conn.execute(
        "INSERT INTO loans(borrower_id, lender_id, place_id, principal_cents, "
        "remaining_cents, weekly_payment_cents, missed_weeks, status, started_tick) "
        "VALUES (2, 1, NULL, 10000, 10000, 2500, ?, 'active', 0)",
        (banking.DEFAULT_AFTER_MISSED_WEEKS - 1,),
    )
    conn.commit()

    res = banking.collect_payments(conn, tick=96 * 14, seed="def-seed")
    assert res["defaulted"] == 1

    tr = conn.execute(
        "SELECT trust, reliability, grudge, reason FROM trust_scores WHERE a_id = 1 AND b_id = 2"
    ).fetchone()
    assert tr is not None
    assert float(tr["trust"]) < 50.0
    assert float(tr["reliability"]) < 50.0
    assert float(tr["grudge"]) >= 12.0
    assert tr["reason"] == "loan_default"

    gos = conn.execute(
        "SELECT sentiment, source_id, subject_id FROM gossip_items ORDER BY id DESC LIMIT 1"
    ).fetchone()
    assert gos is not None
    assert gos["sentiment"] == "negative"
    assert int(gos["source_id"]) == 1
    assert int(gos["subject_id"]) == 2
    conn.close()


def test_hardship_wave_cools_immigration_and_tilts_peace_balance(tmp_path):
    p = tmp_path / "growth_rec.db"
    conn = dbmod.connect(p)
    _seed_pair(conn)
    hardship_events.ensure_hardship_schema(conn)
    reconciliation.ensure_reconciliation_schema(conn)

    assert growth.effective_immigration_cap(conn, 3) == 3

    conn.execute(
        "INSERT INTO hardship_events(day, kind, a_id, b_id, amount_cents, trigger, summary) "
        "VALUES "
        "(10, 'price_squeeze', 2, 1, 0, 'brownout', 'squeeze'), "
        "(11, 'feud_flareup', 1, 2, 0, 'storm', 'flareup')"
    )
    conn.execute(
        "INSERT INTO reconciliation_truces(day, a_id, b_id, mediator_id, grudge_drop, summary) "
        "VALUES (12, 1, 2, 1, 5.0, 'quiet truce')"
    )
    conn.commit()

    # Active hardship wave (>= 2 events in 7 days) reduces immigration cap by 1
    assert growth.effective_immigration_cap(conn, 3) == 2

    # reconciliation_summary tracks both truces and hardship flare-ups
    summary = reconciliation.reconciliation_summary(conn)
    assert summary["total_truces"] == 1
    assert summary["hardship_flareups"] == 1
    assert summary["peace_balance"] == 0
    conn.close()
