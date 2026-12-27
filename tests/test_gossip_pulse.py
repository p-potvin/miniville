"""Tests for Per-Subject Gossip Reputation Pulse (v1.57)."""
from __future__ import annotations

from miniville import db as dbmod, gossip, gossip_pulse


def test_gossip_pulse_aggregates_sentiment_and_reach(tmp_path):
    p = tmp_path / "gp.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Source', 30, 'F', 1, 0)")
    src = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Target', 31, 'M', 1, 0)")
    tgt = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    gossip.ensure_gossip_schema(c)
    c.execute(
        "INSERT INTO gossip_items (day, source_id, subject_id, sentiment, reach_count, trust_delta, summary) VALUES (10, ?, ?, 'positive', 3, 1.5, 'Good')",
        (src, tgt),
    )
    c.execute(
        "INSERT INTO gossip_items (day, source_id, subject_id, sentiment, reach_count, trust_delta, summary) VALUES (11, ?, ?, 'negative', 2, -1.5, 'Bad')",
        (src, tgt),
    )
    c.commit()

    pulse = gossip_pulse.gossip_reputation_pulse(c, limit=5)
    assert len(pulse) == 1
    assert pulse[0]["name"] == "Target"
    assert pulse[0]["mentions"] == 2
    assert pulse[0]["positive_count"] == 1
    assert pulse[0]["negative_count"] == 1
    assert pulse[0]["total_reach"] == 5
    c.close()
