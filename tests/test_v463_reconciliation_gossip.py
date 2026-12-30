"""Tests for v4.63 positive gossip_items on cross-clique summits and direct apologies."""
from __future__ import annotations

from miniville import db as dbmod, reconciliation, trust_ledger


def _add_agent(c, name: str) -> int:
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (name,))
    return int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])


def test_direct_apology_emits_positive_gossip(tmp_path):
    p = tmp_path / "rec_apology.db"
    c = dbmod.connect(p)
    a, b = _add_agent(c, "Alice"), _add_agent(c, "Bob")
    c.execute(
        "INSERT INTO relationships (a_id, b_id, affinity, last_met_tick) VALUES (?, ?, 20.0, 0)",
        (min(a, b), max(a, b)),
    )
    trust_ledger.adjust_trust(c, a, b, day=1, trust_delta=-4.0, grudge_delta=8.0, reason="spat")
    c.commit()

    res = reconciliation.daily_direct_apologies(c, day=2)
    c.commit()
    assert res["held"] is True and res["apologies"] == 1

    row = c.execute(
        "SELECT source_id, subject_id, sentiment, reach_count, trust_delta, summary FROM gossip_items"
    ).fetchone()
    assert row is not None
    assert row["source_id"] == a and row["subject_id"] == b
    assert row["sentiment"] == "positive"
    assert row["reach_count"] == 1 and row["trust_delta"] == 1.0
    assert "Bob" in row["summary"] and "Alice" in row["summary"]
    c.close()


def test_cross_clique_summit_emits_positive_gossip(tmp_path):
    p = tmp_path / "rec_summit.db"
    c = dbmod.connect(p)
    a, b, m = _add_agent(c, "Alice"), _add_agent(c, "Bob"), _add_agent(c, "Maya")
    c.execute("INSERT INTO social_cliques (day, name, size, avg_affinity, avg_trust, summary) VALUES (1, 'North', 1, 50, 50, '')")
    c1 = int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    c.execute("INSERT INTO social_cliques (day, name, size, avg_affinity, avg_trust, summary) VALUES (1, 'South', 1, 50, 50, '')")
    c2 = int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    c.execute("INSERT INTO clique_members (clique_id, agent_id) VALUES (?, ?)", (c1, a))
    c.execute("INSERT INTO clique_members (clique_id, agent_id) VALUES (?, ?)", (c2, b))
    c.execute(
        "INSERT INTO clique_rivalries (day, clique_a_id, clique_b_id, grudge_edges, avg_grudge, summary) VALUES (1, ?, ?, 1, 10.0, 'Rivalry')",
        (c1, c2),
    )
    trust_ledger.adjust_trust(c, a, b, day=1, trust_delta=-10.0, grudge_delta=10.0, reason="feud")
    trust_ledger.adjust_trust(c, a, m, day=1, trust_delta=20.0, reason="ally")
    trust_ledger.adjust_trust(c, b, m, day=1, trust_delta=20.0, reason="ally")
    c.commit()

    res = reconciliation.maybe_cross_clique_summit(c, day=2)
    c.commit()
    assert res["held"] is True and res["cooled"] == 1

    row = c.execute(
        "SELECT subject_id, sentiment, reach_count, trust_delta, summary FROM gossip_items"
    ).fetchone()
    assert row is not None
    assert row["subject_id"] == m
    assert row["sentiment"] == "positive"
    assert row["reach_count"] == 2 and row["trust_delta"] == 2.0
    assert "Maya" in row["summary"] and "summit" in row["summary"]
    c.close()
