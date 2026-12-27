"""Tests for Aged Low-Reach Gossip Pruning (v1.61)."""
from __future__ import annotations

from miniville import db as dbmod, gossip, gossip_cooling


def test_prune_stale_gossip_keeps_recent_and_high_reach(tmp_path):
    p = tmp_path / "gc.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('A', 30, 'F', 1, 0)")
    a = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('B', 31, 'M', 1, 0)")
    b = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    gossip.ensure_gossip_schema(c)
    c.execute("INSERT INTO gossip_items (day, source_id, subject_id, sentiment, reach_count, trust_delta, summary) VALUES (5, ?, ?, 'neutral', 1, 0, 'Old tiny')", (a, b))
    c.execute("INSERT INTO gossip_items (day, source_id, subject_id, sentiment, reach_count, trust_delta, summary) VALUES (5, ?, ?, 'negative', 4, -2, 'Old big')", (a, b))
    c.execute("INSERT INTO gossip_items (day, source_id, subject_id, sentiment, reach_count, trust_delta, summary) VALUES (70, ?, ?, 'neutral', 1, 0, 'Recent tiny')", (a, b))
    c.commit()

    res = gossip_cooling.prune_stale_gossip(c, day=80)
    assert res["pruned"] == 1
    assert c.execute("SELECT COUNT(*) AS n FROM gossip_items").fetchone()["n"] == 2
    c.close()
