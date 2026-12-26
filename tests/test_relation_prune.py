"""Tests for bounded SQLite relation pruning (v1.19)."""
from __future__ import annotations

from miniville import db as dbmod, gossip, relation_prune, trust_ledger


def test_prune_removes_only_stale_neutral_rows(tmp_path):
    p = tmp_path / "rp.db"
    c = dbmod.connect(p)
    ids = []
    for nm in ("A", "B", "C"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
        ids.append(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    a, b, d = ids

    # Stale neutral row (should be pruned)
    trust_ledger.adjust_trust(c, a, b, day=1, trust_delta=0.0, reliability_delta=0.0, grudge_delta=0.0, reason="flat")
    # Stale meaningful row (must be kept)
    trust_ledger.adjust_trust(c, a, d, day=1, trust_delta=20.0, reason="friend")
    # Old gossip (should be pruned)
    gossip.ensure_gossip_schema(c)
    c.execute(
        "INSERT INTO gossip_items (day, source_id, subject_id, sentiment, reach_count, trust_delta, summary) VALUES (1, ?, ?, 'positive', 2, 1.5, 'old')",
        (a, b),
    )
    c.commit()

    res = relation_prune.prune_relations(c, day=200, force=True)
    assert res["pruned"] is True
    assert res["trust_removed"] == 1
    assert res["gossip_removed"] == 1
    assert c.execute("SELECT COUNT(*) AS n FROM trust_scores").fetchone()["n"] == 1
    assert c.execute("SELECT COUNT(*) AS n FROM gossip_items").fetchone()["n"] == 0

    # Cooldown skips next day
    assert relation_prune.prune_relations(c, day=201, force=False)["reason"] == "cooldown"
    c.close()
