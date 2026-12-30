"""Tests for v4.52: household alliance gifts emit positive gossip_items."""
from __future__ import annotations

from miniville import db as dbmod, household_gifts, trust_ledger


def test_household_gift_emits_positive_gossip():
    conn = dbmod.connect(":memory:")
    trust_ledger.ensure_trust_schema(conn)
    household_gifts.ensure_household_gifts_schema(conn)
    conn.execute("INSERT INTO households(id, name) VALUES (1, 'Oak House'), (2, 'Elm House')")
    conn.execute(
        """INSERT INTO agents(id, name, age, alive, is_child, occupation, standing, household_id)
           VALUES (1, 'Alice', 35, 1, 0, 'clerk', 10, 1),
                  (2, 'Bob', 36, 1, 0, 'baker', 8, 2)"""
    )
    conn.execute(
        """INSERT INTO agent_state(agent_id, money_cents, place_id, activity, mood)
           VALUES (1, 100000, NULL, 'idle', 'calm'),
                  (2, 50000, NULL, 'idle', 'calm')"""
    )
    conn.execute(
        """INSERT INTO relationships(a_id, b_id, familiarity, affinity, romance, label, interactions, last_met_tick)
           VALUES (1, 2, 50.0, 60.0, 0.0, 'friend', 6, 0)"""
    )
    conn.execute(
        """INSERT INTO household_alliances(day, hh_a_id, hh_b_id, bridge_links, avg_affinity)
           VALUES (5, 1, 2, 2, 60.0)"""
    )

    before_total = conn.execute("SELECT SUM(money_cents) AS s FROM agent_state").fetchone()["s"]
    res = household_gifts.maybe_exchange_alliance_gifts(conn, day=6)
    after_total = conn.execute("SELECT SUM(money_cents) AS s FROM agent_state").fetchone()["s"]

    assert before_total == after_total
    assert res["gifts"] == 1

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
    assert "alliance gift" in grow["summary"]
