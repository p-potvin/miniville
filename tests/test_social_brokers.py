"""Tests for Cross-Clique Bridge Broker Scorer (v1.59)."""
from __future__ import annotations

from miniville import coalitions, db as dbmod, social_brokers, trust_ledger


def test_top_social_brokers_identifies_multi_clique_connector(tmp_path):
    p = tmp_path / "sb.db"
    c = dbmod.connect(p)
    ids = []
    for nm in ("A1", "A2", "A3", "B1", "B2", "B3", "Broker"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
        ids.append(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    a1, a2, a3, b1, b2, b3, broker = ids

    for x, y in ((a1, a2), (a2, a3), (a1, a3), (b1, b2), (b2, b3), (b1, b3)):
        c.execute(
            "INSERT INTO relationships (a_id, b_id, familiarity, affinity, label) VALUES (?, ?, 80, 75, 'friend')",
            (min(x, y), max(x, y)),
        )
    coalitions.recompute_coalitions(c, day=7, force=True)

    trust_ledger.adjust_trust(c, broker, a1, day=7, trust_delta=15.0, reason="friend")
    trust_ledger.adjust_trust(c, broker, b1, day=7, trust_delta=18.0, reason="friend")
    c.commit()

    brokers = social_brokers.top_social_brokers(c, limit=5)
    assert len(brokers) == 1
    assert brokers[0]["name"] == "Broker"
    assert brokers[0]["cliques_connected"] == 2
    assert brokers[0]["warm_contacts"] == 2
    c.close()
