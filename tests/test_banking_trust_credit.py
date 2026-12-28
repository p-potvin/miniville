"""Cross-module tests for banking <-> trust_scores <-> civic_reputation (v3.19-v3.22)."""
from __future__ import annotations

from miniville import banking, db as dbmod, relief, trust_ledger


def _seed(conn):
    for aid, name, cash in (
        (1, "LenderLow", 300000),
        (2, "LenderHigh", 300000),
        (3, "LenderFeud", 300000),
        (4, "Borrower", 10000),
    ):
        conn.execute(
            "INSERT INTO agents(id, name, age, sex, alive, is_child, standing) VALUES (?, ?, 36, 'F', 1, 0, 5)",
            (aid, name),
        )
        conn.execute(
            "INSERT OR REPLACE INTO agent_state(agent_id, money_cents) VALUES (?, ?)",
            (aid, cash),
        )


def test_rank_eligible_lenders_filters_grudge_and_sorts_by_trust(tmp_path):
    p = tmp_path / "bank_rank.db"
    conn = dbmod.connect(p)
    _seed(conn)

    trust_ledger.adjust_trust(conn, 1, 4, day=1, trust_delta=-10.0, reliability_delta=-5.0, reason="meh")
    trust_ledger.adjust_trust(conn, 2, 4, day=1, trust_delta=20.0, reliability_delta=15.0, reason="ally")
    trust_ledger.adjust_trust(conn, 3, 4, day=1, trust_delta=-15.0, grudge_delta=22.0, reason="feud")

    pool = [{"id": 1}, {"id": 2}, {"id": 3}]
    ranked = banking.rank_eligible_lenders(conn, pool, borrower_id=4)
    assert [ld["id"] for ld in ranked] == [2, 1]  # feud lender 3 excluded; high-trust 2 first
    conn.close()


def test_civic_credit_bonus_rewards_high_civic_standing_and_caps(tmp_path):
    p = tmp_path / "bank_civic.db"
    conn = dbmod.connect(p)
    _seed(conn)
    assert banking.civic_credit_bonus_cents(conn, 4, 50000) == 50000

    relief.ensure_relief_schema(conn)
    conn.execute(
        "INSERT INTO relief_drives(day, year, trigger_kind, district, organizer_agent_id, "
        "donors_count, recipients_count, raised_cents, distributed_cents, summary) "
        "VALUES (5, 1, 'mutual_aid', 'Townwide', 4, 1, 1, 5000, 5000, 'test')"
    )
    conn.execute(
        "INSERT INTO fire_brigade(agent_id, district, role, drills_completed, rescues_count, joined_tick) "
        "VALUES (4, 'Downtown', 'volunteer', 3, 1, 0)"
    )
    boosted = banking.civic_credit_bonus_cents(conn, 4, 50000)
    assert boosted == 55000
    assert banking.civic_credit_bonus_cents(conn, 4, 150000) == 150000
    conn.close()
