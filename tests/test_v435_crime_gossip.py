"""Tests for v4.35: crime._grudge emits negative gossip_items against the thief."""
from __future__ import annotations

from miniville import crime, db as dbmod, trust_ledger


def test_crime_grudge_emits_negative_gossip():
    conn = dbmod.connect(":memory:")
    trust_ledger.ensure_trust_schema(conn)
    conn.execute(
        """INSERT INTO agents(id, name, age, alive, is_child, occupation, standing)
           VALUES (1, 'Clara', 34, 1, 0, 'grocer', 10),
                  (2, 'Dorian', 27, 1, 0, 'laborer', 2)"""
    )
    conn.execute(
        """INSERT INTO agent_state(agent_id, money_cents, place_id, activity, mood)
           VALUES (1, 50000, NULL, 'idle', 'calm'),
                  (2, 10000, NULL, 'idle', 'calm')"""
    )

    crime._grudge(conn, victim=1, thief=2)

    trow = conn.execute(
        "SELECT trust, reliability, grudge FROM trust_scores WHERE a_id=1 AND b_id=2"
    ).fetchone()
    assert trow is not None
    assert float(trow["grudge"]) >= 10.0

    grow = conn.execute(
        "SELECT source_id, subject_id, sentiment, reach_count, trust_delta, summary "
        "FROM gossip_items ORDER BY id DESC LIMIT 1"
    ).fetchone()
    assert grow is not None
    assert int(grow["source_id"]) == 1
    assert int(grow["subject_id"]) == 2
    assert grow["sentiment"] == "negative"
    assert int(grow["reach_count"]) == 2
    assert float(grow["trust_delta"]) == -2.0
    assert "Clara accuses Dorian of theft" in grow["summary"]
