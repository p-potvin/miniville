"""Tests for v4.69 clique_morale_summary in clique_morale."""
from __future__ import annotations

from miniville import clique_morale, db as dbmod, trust_ledger


def _add_adult(c, name: str) -> int:
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (name,))
    return int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])


def test_clique_morale_summary_ranks_circles(tmp_path):
    p = tmp_path / "cm_v469.db"
    c = dbmod.connect(p)
    a1, a2, b1, b2 = _add_adult(c, "A1"), _add_adult(c, "A2"), _add_adult(c, "B1"), _add_adult(c, "B2")
    c.execute("INSERT INTO social_cliques (day, name, size, avg_affinity, avg_trust, summary) VALUES (1, 'Sunny', 2, 70, 70, '')")
    c1 = int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    c.execute("INSERT INTO social_cliques (day, name, size, avg_affinity, avg_trust, summary) VALUES (1, 'Stormy', 2, 30, 30, '')")
    c2 = int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    c.execute("INSERT INTO clique_members (clique_id, agent_id) VALUES (?, ?)", (c1, a1))
    c.execute("INSERT INTO clique_members (clique_id, agent_id) VALUES (?, ?)", (c1, a2))
    c.execute("INSERT INTO clique_members (clique_id, agent_id) VALUES (?, ?)", (c2, b1))
    c.execute("INSERT INTO clique_members (clique_id, agent_id) VALUES (?, ?)", (c2, b2))

    trust_ledger.adjust_trust(c, a1, a2, day=1, trust_delta=30.0, reason="bond")
    trust_ledger.adjust_trust(c, b1, b2, day=1, trust_delta=-20.0, grudge_delta=20.0, reason="feud")
    c.commit()

    summ = clique_morale.clique_morale_summary(c, limit=10)
    assert summ["count"] == 2
    assert summ["top_circle"]["name"] == "Sunny"
    assert summ["lowest_circle"]["name"] == "Stormy"
    assert summ["top_circle"]["morale_score"] > summ["lowest_circle"]["morale_score"]
    assert summ["avg_morale"] > 0.0
    c.close()
