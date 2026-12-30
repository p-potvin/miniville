"""Tests for v4.78 coalitions_summary in trust_coalitions."""
from __future__ import annotations

from miniville import db as dbmod, trust_coalitions, trust_ledger


def _add_adult(c, name: str) -> int:
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (name,))
    return int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])


def test_coalitions_summary_separates_pileons(tmp_path):
    p = tmp_path / "tc_v478.db"
    c = dbmod.connect(p)
    a, b, d, tgt = _add_adult(c, "A"), _add_adult(c, "B"), _add_adult(c, "D"), _add_adult(c, "Target")
    c.execute("INSERT INTO social_cliques (day, name, size, avg_affinity, avg_trust, summary) VALUES (1, 'Pack', 2, 60, 60, '')")
    c1 = int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    c.execute("INSERT INTO clique_members (clique_id, agent_id) VALUES (?, ?)", (c1, a))
    c.execute("INSERT INTO clique_members (clique_id, agent_id) VALUES (?, ?)", (c1, b))

    trust_ledger.adjust_trust(c, a, tgt, day=1, trust_delta=-15.0, grudge_delta=12.0, reason="feud")
    trust_ledger.adjust_trust(c, b, tgt, day=1, trust_delta=-15.0, grudge_delta=12.0, reason="feud")
    trust_ledger.adjust_trust(c, d, tgt, day=1, trust_delta=-20.0, grudge_delta=18.0, reason="feud")
    c.commit()

    summ = trust_coalitions.coalitions_summary(c, limit=10)
    assert summ["total"] == 3
    assert summ["clique_pileons"] == 1
    assert summ["shared_rivals"] == 2
    assert summ["top_coalition"]["same_clique"] is True
    assert summ["top_coalition"]["target_name"] == "Target"
    c.close()
