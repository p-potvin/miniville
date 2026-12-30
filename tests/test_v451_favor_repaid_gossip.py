"""Tests for v4.51: repaid favors emit positive gossip_items for the debtor."""
from __future__ import annotations

import random

from miniville import db as dbmod, favors, trust_ledger


def test_favor_repaid_emits_positive_gossip():
    conn = dbmod.connect(":memory:")
    trust_ledger.ensure_trust_schema(conn)
    conn.execute(
        """INSERT INTO agents(id, name, age, alive, is_child, occupation, standing)
           VALUES (1, 'Nora', 30, 1, 0, 'clerk', 8),
                  (2, 'Paul', 33, 1, 0, 'baker', 8)"""
    )
    conn.execute(
        """INSERT INTO agent_state(agent_id, money_cents, place_id, activity, mood)
           VALUES (1, 50000, NULL, 'idle', 'content'),
                  (2, 50000, NULL, 'idle', 'content')"""
    )
    conn.execute(
        """INSERT INTO relationships(a_id, b_id, familiarity, affinity, romance, label, interactions, last_met_tick)
           VALUES (1, 2, 40.0, 40.0, 0.0, 'friend', 4, 0)"""
    )
    conn.execute(
        "INSERT INTO debts(debtor_id, creditor_id, kind, created_tick) VALUES (1, 2, 'coffee_run', 0)"
    )

    class AlwaysRepay:
        def random(self):
            return 0.0

    favors.maybe_repay_debt(conn, 1, 2, place_id=1, tick=10 * 48, tone="warm", r=AlwaysRepay())

    grow = conn.execute(
        "SELECT source_id, subject_id, sentiment, reach_count, trust_delta, summary "
        "FROM gossip_items ORDER BY id DESC LIMIT 1"
    ).fetchone()
    assert grow is not None
    assert int(grow["source_id"]) == 2
    assert int(grow["subject_id"]) == 1
    assert grow["sentiment"] == "positive"
    assert int(grow["reach_count"]) == 1
    assert float(grow["trust_delta"]) == 1.5
    assert "Nora repaid a coffee run favor to Paul" in grow["summary"]
