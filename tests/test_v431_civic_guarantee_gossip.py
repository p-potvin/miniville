"""Tests for v4.31: positive gossip_items emitted on civic loan cosigns and peace bonds."""
from __future__ import annotations

from miniville import civic_guarantees, db as dbmod, trust_ledger


def _seed_agents(conn, names=("Alice", "Bob", "Carol")):
    ids = []
    for i, name in enumerate(names, start=1):
        conn.execute(
            """INSERT INTO agents(id, name, age, alive, is_child, occupation, standing)
               VALUES (?, ?, 35, 1, 0, 'clerk', 10)""",
            (i, name),
        )
        conn.execute(
            """INSERT INTO agent_state(agent_id, money_cents, place_id, activity, mood)
               VALUES (?, 200000, NULL, 'idle', 'calm')""",
            (i,),
        )
        ids.append(i)
    return ids


def test_loan_cosign_emits_positive_gossip():
    conn = dbmod.connect(":memory:")
    guarantor_id, borrower_id, lender_id = _seed_agents(conn, ("Grace", "Ben", "Liam"))
    trust_ledger.ensure_trust_schema(conn)
    trust_ledger.adjust_trust(
        conn, guarantor_id, borrower_id, day=1,
        trust_delta=30.0, reliability_delta=20.0, reason="friend",
    )
    conn.execute(
        """INSERT INTO loans(
               lender_id, borrower_id, principal_cents, remaining_cents,
               weekly_payment_cents, started_tick, missed_weeks, status
           ) VALUES (?, ?, 30000, 30000, 5000, 0, 2, 'active')""",
        (lender_id, borrower_id),
    )

    before_total = (
        conn.execute("SELECT SUM(money_cents) AS s FROM agent_state").fetchone()["s"]
        + conn.execute("SELECT balance_cents AS b FROM town_account").fetchone()["b"]
    )
    res = civic_guarantees.daily_civic_guarantees(conn, day=10)
    after_total = (
        conn.execute("SELECT SUM(money_cents) AS s FROM agent_state").fetchone()["s"]
        + conn.execute("SELECT balance_cents AS b FROM town_account").fetchone()["b"]
    )

    assert res["loans_rescued"] == 1
    assert before_total == after_total
    row = conn.execute(
        "SELECT source_id, subject_id, sentiment, reach_count, trust_delta, summary "
        "FROM gossip_items ORDER BY id DESC LIMIT 1"
    ).fetchone()
    assert row is not None
    assert int(row["source_id"]) == borrower_id
    assert int(row["subject_id"]) == guarantor_id
    assert row["sentiment"] == "positive"
    assert int(row["reach_count"]) == 2
    assert float(row["trust_delta"]) == 2.0
    assert "Grace backed" in row["summary"]


def test_peace_bond_emits_positive_gossip():
    conn = dbmod.connect(":memory:")
    a_id, b_id, med_id = _seed_agents(conn, ("Aria", "Bram", "Mina"))
    trust_ledger.ensure_trust_schema(conn)
    trust_ledger.adjust_trust(
        conn, a_id, b_id, day=1, trust_delta=-20.0, grudge_delta=25.0, reason="feud",
    )
    trust_ledger.adjust_trust(
        conn, b_id, a_id, day=1, trust_delta=-20.0, grudge_delta=25.0, reason="feud",
    )
    for x in (a_id, b_id):
        trust_ledger.adjust_trust(
            conn, x, med_id, day=1, trust_delta=25.0, reliability_delta=15.0, reason="ally",
        )

    before_total = (
        conn.execute("SELECT SUM(money_cents) AS s FROM agent_state").fetchone()["s"]
        + conn.execute("SELECT balance_cents AS b FROM town_account").fetchone()["b"]
    )
    res = civic_guarantees.daily_civic_guarantees(conn, day=10)
    after_total = (
        conn.execute("SELECT SUM(money_cents) AS s FROM agent_state").fetchone()["s"]
        + conn.execute("SELECT balance_cents AS b FROM town_account").fetchone()["b"]
    )

    assert res["peace_bonds_posted"] == 1
    assert before_total == after_total
    row = conn.execute(
        "SELECT subject_id, sentiment, reach_count, trust_delta, summary "
        "FROM gossip_items ORDER BY id DESC LIMIT 1"
    ).fetchone()
    assert row is not None
    assert int(row["subject_id"]) == med_id
    assert row["sentiment"] == "positive"
    assert int(row["reach_count"]) == 2
    assert float(row["trust_delta"]) == 2.5
    assert "peace bond" in row["summary"]
