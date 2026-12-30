"""Tests for v4.76 same_clique detection and heat boost in trust_hotspots."""
from __future__ import annotations

from miniville import db as dbmod, trust_hotspots, trust_ledger


def _add_adult(c, name: str) -> int:
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (name,))
    return int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])


def test_feud_hotspots_tags_and_boosts_same_clique(tmp_path):
    p = tmp_path / "hs_v476.db"
    c = dbmod.connect(p)
    a, b, x, y = _add_adult(c, "A"), _add_adult(c, "B"), _add_adult(c, "X"), _add_adult(c, "Y")
    c.execute("INSERT INTO social_cliques (day, name, size, avg_affinity, avg_trust, summary) VALUES (1, 'Inner', 2, 50, 50, '')")
    c1 = int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    c.execute("INSERT INTO clique_members (clique_id, agent_id) VALUES (?, ?)", (c1, a))
    c.execute("INSERT INTO clique_members (clique_id, agent_id) VALUES (?, ?)", (c1, b))

    # Same grudge level on both pairs; A vs B are in the same clique so A vs B should rank higher (+2.0 heat)
    trust_ledger.adjust_trust(c, a, b, day=1, trust_delta=-10.0, grudge_delta=15.0, reason="rift")
    trust_ledger.adjust_trust(c, x, y, day=1, trust_delta=-10.0, grudge_delta=15.0, reason="rift")
    c.commit()

    spots = trust_hotspots.feud_hotspots(c, limit=5)
    assert len(spots) == 2
    assert spots[0]["a_name"] == "A" and spots[0]["b_name"] == "B"
    assert spots[0]["same_clique"] is True
    assert spots[1]["same_clique"] is False
    assert spots[0]["heat_score"] == spots[1]["heat_score"] + 2.0
    c.close()
