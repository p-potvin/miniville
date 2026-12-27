"""Tests for Trust-Weighted Social Capital & Village Pillars (v1.31)."""
from __future__ import annotations

from miniville import db as dbmod, neighbor_aid, reconciliation, social_influence, trust_ledger


def test_top_social_pillars_ranks_by_trust_truces_and_aid(tmp_path):
    p = tmp_path / "si.db"
    c = dbmod.connect(p)
    ids = []
    for nm, cents in (("Pillar", 15000), ("Friend", 900), ("Neighbor", 10000)):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child, standing) VALUES (?, 35, 'F', 1, 0, 10)", (nm,))
        aid = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        c.execute("INSERT INTO agent_state (agent_id, money_cents) VALUES (?, ?)", (aid, cents))
        ids.append(aid)
    pillar, friend, neighbor = ids

    trust_ledger.adjust_trust(c, pillar, friend, day=1, trust_delta=20, reason="friend")
    trust_ledger.adjust_trust(c, friend, pillar, day=1, trust_delta=20, reason="friend")
    trust_ledger.adjust_trust(c, neighbor, pillar, day=1, trust_delta=15, reason="friend")
    reconciliation.ensure_reconciliation_schema(c)
    c.execute(
        "INSERT INTO reconciliation_truces (day, mediator_id, a_id, b_id, grudge_drop, summary) VALUES (2, ?, ?, ?, 10, 'Truce')",
        (pillar, friend, neighbor),
    )
    neighbor_aid.daily_mutual_aid(c, day=2)
    c.commit()

    pillars = social_influence.top_social_pillars(c, limit=5)
    assert len(pillars) >= 1
    assert pillars[0]["name"] == "Pillar"
    assert pillars[0]["truces_mediated"] == 1
    assert pillars[0]["aid_given_count"] == 1
    assert pillars[0]["trusted_by_count"] == 2
    assert pillars[0]["social_capital"] == 11.5
    c.close()
