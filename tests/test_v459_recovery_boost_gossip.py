"""Tests for v4.59 mutual-friend grudge cooling gossip emission."""
from __future__ import annotations

from miniville import db as dbmod, trust_ledger, trust_recovery_boost


def test_mutual_friend_cooling_emits_positive_gossip(tmp_path):
    p = tmp_path / "rb_gossip.db"
    c = dbmod.connect(p)
    ids = []
    for nm in ("Alice", "Bob", "Cara"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
        ids.append(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    a, b, f = ids

    # Alice and Bob have a mild grudge; both trust Cara (>= 60.0).
    trust_ledger.adjust_trust(c, a, b, day=1, trust_delta=-5.0, grudge_delta=5.0, reason="spat")
    trust_ledger.adjust_trust(c, a, f, day=1, trust_delta=20.0, reason="friend")
    trust_ledger.adjust_trust(c, b, f, day=1, trust_delta=20.0, reason="friend")
    c.commit()

    res = trust_recovery_boost.daily_mutual_friend_cooling(c, day=2)
    c.commit()
    assert res["cooled"] == 1

    row = c.execute(
        "SELECT day, source_id, subject_id, sentiment, reach_count, trust_delta, summary FROM gossip_items"
    ).fetchone()
    assert row is not None
    assert row["day"] == 2
    assert row["source_id"] == a
    assert row["subject_id"] == f
    assert row["sentiment"] == "positive"
    assert row["reach_count"] == 1
    assert row["trust_delta"] == 1.0
    assert "Cara" in row["summary"]
    assert "Alice" in row["summary"] and "Bob" in row["summary"]
    c.close()
