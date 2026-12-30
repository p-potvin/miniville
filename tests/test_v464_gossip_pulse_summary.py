"""Tests for v4.64 gossip_buzz_summary in gossip_pulse."""
from __future__ import annotations

from miniville import db as dbmod, gossip, gossip_pulse


def _add_agent(c, name: str) -> int:
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (name,))
    return int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])


def test_gossip_buzz_summary_separates_praised_and_embattled(tmp_path):
    p = tmp_path / "gp_v464.db"
    c = dbmod.connect(p)
    a, b, s = _add_agent(c, "Alice"), _add_agent(c, "Bob"), _add_agent(c, "Sam")
    gossip.ensure_gossip_schema(c)
    # Alice praised twice
    c.execute(
        "INSERT INTO gossip_items (day, source_id, subject_id, sentiment, reach_count, trust_delta, summary) VALUES (5, ?, ?, 'positive', 2, 1.5, 'Helped')",
        (s, a),
    )
    c.execute(
        "INSERT INTO gossip_items (day, source_id, subject_id, sentiment, reach_count, trust_delta, summary) VALUES (6, ?, ?, 'positive', 1, 1.0, 'Kind')",
        (b, a),
    )
    # Bob embattled twice
    c.execute(
        "INSERT INTO gossip_items (day, source_id, subject_id, sentiment, reach_count, trust_delta, summary) VALUES (5, ?, ?, 'negative', 2, -1.5, 'Feud')",
        (s, b),
    )
    c.execute(
        "INSERT INTO gossip_items (day, source_id, subject_id, sentiment, reach_count, trust_delta, summary) VALUES (6, ?, ?, 'negative', 2, -2.0, 'Scandal')",
        (a, b),
    )
    c.commit()

    summ = gossip_pulse.gossip_buzz_summary(c, limit=10)
    assert summ["total_subjects"] == 2
    assert summ["total_mentions"] == 4
    assert summ["top_praised"]["name"] == "Alice"
    assert summ["top_praised"]["net_sentiment"] == 2
    assert summ["top_embattled"]["name"] == "Bob"
    assert summ["top_embattled"]["net_sentiment"] == -2
    c.close()
