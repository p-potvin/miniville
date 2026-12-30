"""Tests for v4.73 strained circle morale alert in relation_alerts."""
from __future__ import annotations

from miniville import db as dbmod, relation_alerts, trust_ledger


def _add_adult(c, name: str) -> int:
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (name,))
    return int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])


def test_relation_alerts_includes_strained_circle_morale(tmp_path):
    p = tmp_path / "ra_morale.db"
    c = dbmod.connect(p)
    b1, b2 = _add_adult(c, "B1"), _add_adult(c, "B2")
    c.execute("INSERT INTO social_cliques (day, name, size, avg_affinity, avg_trust, summary) VALUES (1, 'Stormy', 2, 20, 20, '')")
    cid = int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    c.execute("INSERT INTO clique_members (clique_id, agent_id) VALUES (?, ?)", (cid, b1))
    c.execute("INSERT INTO clique_members (clique_id, agent_id) VALUES (?, ?)", (cid, b2))
    trust_ledger.adjust_trust(c, b1, b2, day=1, trust_delta=-30.0, grudge_delta=25.0, reason="feud")
    c.commit()

    res = relation_alerts.relation_storylines(c)
    assert res["morale_alert"] is not None
    assert res["morale_alert"]["name"] == "Stormy"
    assert any(h.startswith("Circle Morale: Stormy strained at ") for h in res["headlines"])
    c.close()
