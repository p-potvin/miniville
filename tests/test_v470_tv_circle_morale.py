"""Tests for v4.70 strained circle morale alert on TV ticker."""
from __future__ import annotations

from miniville import db as dbmod, trust_ledger, tv


def _add_adult(c, name: str) -> int:
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (name,))
    return int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])


def test_tv_ticker_shows_strained_circle_morale(tmp_path):
    p = tmp_path / "tv_morale.db"
    c = dbmod.connect(p)
    b1, b2 = _add_adult(c, "B1"), _add_adult(c, "B2")
    c.execute("INSERT INTO social_cliques (day, name, size, avg_affinity, avg_trust, summary) VALUES (1, 'Stormy', 2, 20, 20, '')")
    c1 = int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    c.execute("INSERT INTO clique_members (clique_id, agent_id) VALUES (?, ?)", (c1, b1))
    c.execute("INSERT INTO clique_members (clique_id, agent_id) VALUES (?, ?)", (c1, b2))
    trust_ledger.adjust_trust(c, b1, b2, day=1, trust_delta=-30.0, grudge_delta=25.0, reason="feud")
    c.commit()

    items = tv._broadcast_ticker(c, tick=48)
    hits = [it for it in items if it.get("kind") == "circle_morale"]
    assert len(hits) == 1
    assert hits[0]["badge"] == "📉 CIRCLE MORALE"
    assert "Stormy" in hits[0]["text"]
    c.close()
