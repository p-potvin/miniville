"""Tests for v4.53: household peace talks emit positive gossip_items."""
from __future__ import annotations

from miniville import db as dbmod, household_mediation, trust_ledger


def test_household_peace_talk_emits_positive_gossip():
    conn = dbmod.connect(":memory:")
    trust_ledger.ensure_trust_schema(conn)
    conn.execute("INSERT INTO households(id, name) VALUES (1, 'Maple House')")
    conn.execute(
        """INSERT INTO agents(id, name, age, alive, is_child, occupation, standing, household_id)
           VALUES (1, 'Alice', 35, 1, 0, 'clerk', 10, 1),
                  (2, 'Bob', 36, 1, 0, 'baker', 8, 1)"""
    )
    conn.execute(
        """INSERT INTO agent_state(agent_id, money_cents, place_id, activity, mood)
           VALUES (1, 50000, NULL, 'idle', 'tense'),
                  (2, 50000, NULL, 'idle', 'tense')"""
    )
    conn.execute(
        """INSERT INTO relationships(a_id, b_id, familiarity, affinity, romance, label, interactions, last_met_tick)
           VALUES (1, 2, 60.0, -10.0, 0.0, 'housemate', 8, 0)"""
    )
    trust_ledger.adjust_trust(conn, 1, 2, day=1, grudge_delta=20.0, reason="feud")

    res = household_mediation.daily_household_mediation(conn, day=5)
    assert res["talks"] == 1

    grow = conn.execute(
        "SELECT source_id, subject_id, sentiment, reach_count, trust_delta, summary "
        "FROM gossip_items ORDER BY id DESC LIMIT 1"
    ).fetchone()
    assert grow is not None
    assert int(grow["source_id"]) == 1
    assert int(grow["subject_id"]) == 2
    assert grow["sentiment"] == "positive"
    assert int(grow["reach_count"]) == 1
    assert float(grow["trust_delta"]) == 1.5
    assert "talked things through at Maple House" in grow["summary"]
