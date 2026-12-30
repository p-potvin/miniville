"""Tests for v4.47: neighbor_aid emits positive gossip_items for helpers."""
from __future__ import annotations

from miniville import db as dbmod, neighbor_aid, trust_ledger


def test_neighbor_aid_emits_positive_gossip():
    conn = dbmod.connect(":memory:")
    trust_ledger.ensure_trust_schema(conn)
    neighbor_aid.ensure_neighbor_aid_schema(conn)
    conn.execute(
        """INSERT INTO agents(id, name, age, alive, is_child, occupation, standing)
           VALUES (1, 'Helen', 38, 1, 0, 'baker', 12),
                  (2, 'Owen', 29, 1, 0, 'laborer', 4)"""
    )
    conn.execute(
        """INSERT INTO agent_state(agent_id, money_cents, place_id, activity, mood)
           VALUES (1, 100000, NULL, 'idle', 'calm'),
                  (2, 100, NULL, 'idle', 'worried')"""
    )
    trust_ledger.adjust_trust(conn, 1, 2, day=1, trust_delta=20.0, reliability_delta=10.0, reason="friend")

    before_total = conn.execute("SELECT SUM(money_cents) AS s FROM agent_state").fetchone()["s"]
    res = neighbor_aid.daily_mutual_aid(conn, day=5)
    after_total = conn.execute("SELECT SUM(money_cents) AS s FROM agent_state").fetchone()["s"]

    assert before_total == after_total
    assert res["count"] == 1

    grow = conn.execute(
        "SELECT source_id, subject_id, sentiment, reach_count, trust_delta, summary "
        "FROM gossip_items ORDER BY id DESC LIMIT 1"
    ).fetchone()
    assert grow is not None
    assert int(grow["source_id"]) == 2
    assert int(grow["subject_id"]) == 1
    assert grow["sentiment"] == "positive"
    assert int(grow["reach_count"]) == 2
    assert float(grow["trust_delta"]) == 1.5
    assert "Helen spotted Owen" in grow["summary"]
