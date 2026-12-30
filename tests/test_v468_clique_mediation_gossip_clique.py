"""Tests for v4.68 clique_id tagging on broker-led mediation gossip_items."""
from __future__ import annotations

from miniville import clique_mediation, db as dbmod, trust_ledger


def _add_adult(c, name: str) -> int:
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (name,))
    return int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])


def test_clique_mediation_tags_clique_id_on_gossip(tmp_path):
    p = tmp_path / "cm_v468.db"
    c = dbmod.connect(p)
    a, b, broker = _add_adult(c, "Alice"), _add_adult(c, "Bob"), _add_adult(c, "Broker")
    c.execute("INSERT INTO social_cliques (day, name, size, avg_affinity, avg_trust, summary) VALUES (1, 'East', 2, 50, 50, '')")
    c1 = int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    c.execute("INSERT INTO social_cliques (day, name, size, avg_affinity, avg_trust, summary) VALUES (1, 'West', 1, 50, 50, '')")
    c2 = int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    c.execute("INSERT INTO clique_members (clique_id, agent_id) VALUES (?, ?)", (c1, a))
    c.execute("INSERT INTO clique_members (clique_id, agent_id) VALUES (?, ?)", (c1, broker))
    c.execute("INSERT INTO clique_members (clique_id, agent_id) VALUES (?, ?)", (c2, b))

    # Broker connects East and West with positive trust; Alice resents Bob
    trust_ledger.adjust_trust(c, broker, a, day=1, trust_delta=20.0, reason="ally")
    trust_ledger.adjust_trust(c, broker, b, day=1, trust_delta=20.0, reason="ally")
    trust_ledger.adjust_trust(c, a, b, day=1, trust_delta=-10.0, grudge_delta=10.0, reason="spat")
    c.commit()

    res = clique_mediation.daily_broker_mediation(c, day=2)
    c.commit()
    assert res["mediated"] is True

    row = c.execute(
        "SELECT clique_id, subject_id, sentiment, reach_count FROM gossip_items"
    ).fetchone()
    assert row is not None
    assert row["clique_id"] == c1
    assert row["subject_id"] == broker
    assert row["sentiment"] == "positive"
    assert row["reach_count"] == 2
    c.close()
