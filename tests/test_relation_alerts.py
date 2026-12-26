"""Tests for Emergent Relation Storylines synthesizer (v1.17)."""
from __future__ import annotations

from miniville import db as dbmod, neighbor_aid, reconciliation, relation_alerts, trust_ledger


def test_relation_storylines_collects_headlines(tmp_path):
    p = tmp_path / "ra.db"
    c = dbmod.connect(p)
    ids = []
    for nm, cents in (("Alice", 12000), ("Bob", 900), ("Mayor", 15000)):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 36, 'F', 1, 0)", (nm,))
        aid = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        c.execute("INSERT INTO agent_state (agent_id, money_cents) VALUES (?, ?)", (aid, cents))
        ids.append(aid)
    a, b, mayor = ids

    trust_ledger.adjust_trust(c, a, b, day=1, trust_delta=20, reason="friend")
    trust_ledger.adjust_trust(c, mayor, b, day=1, trust_delta=-10, grudge_delta=22, reason="slander")
    reconciliation.ensure_reconciliation_schema(c)
    c.execute(
        "INSERT INTO reconciliation_truces (day, mediator_id, a_id, b_id, grudge_drop, summary) VALUES (2, ?, ?, ?, 10, 'Truce')",
        (mayor, a, b),
    )
    neighbor_aid.daily_mutual_aid(c, day=2)
    c.commit()

    story = relation_alerts.relation_storylines(c)
    assert story["hottest_grudge"] is not None
    assert story["top_mediator"]["mediator_name"] == "Mayor"
    assert story["latest_aid"] is not None
    assert len(story["headlines"]) >= 3
    c.close()
