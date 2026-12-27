"""Tests for Gossip Retraction & Rumor Pushback (v1.48)."""
from __future__ import annotations

from miniville import db as dbmod, gossip, gossip_retraction, trust_ledger


def test_loyal_ally_pushes_back_against_negative_gossip(tmp_path):
    p = tmp_path / "gr.db"
    c = dbmod.connect(p)
    ids = []
    for nm in ("Source", "Subject", "Defender"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
        ids.append(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    src, sub, def_ = ids

    trust_ledger.adjust_trust(c, src, sub, day=4, trust_delta=-10.0, grudge_delta=8.0, reason="rumor")
    trust_ledger.adjust_trust(c, def_, sub, day=4, trust_delta=25.0, reason="loyal_friend")
    gossip.ensure_gossip_schema(c)
    c.execute(
        "INSERT INTO gossip_items (day, source_id, subject_id, sentiment, reach_count, trust_delta, summary) VALUES (4, ?, ?, 'negative', 2, -2.0, 'Rumor')",
        (src, sub),
    )
    c.commit()

    res = gossip_retraction.daily_rumor_pushback(c, day=5)
    assert res["pushbacks"] == 1
    row = c.execute("SELECT trust, grudge FROM trust_scores WHERE a_id=? AND b_id=?", (src, sub)).fetchone()
    assert row["trust"] == 41.5 and row["grudge"] == 7.0
    c.close()
