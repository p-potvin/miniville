"""Tests for unified trust_brief SQLite aggregator (v2.67)."""
from __future__ import annotations

from miniville import db as dbmod, trust_brief, trust_ledger


def test_relations_brief_combines_all_bounded_signals(tmp_path):
    p = tmp_path / "tbrief.db"
    c = dbmod.connect(p)
    for nm in ("Alice", "Bob", "Carol"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
    trust_ledger.adjust_trust(c, 1, 3, day=2, trust_delta=-20.0, grudge_delta=15.0, reason="feud")
    trust_ledger.adjust_trust(c, 2, 3, day=2, trust_delta=20.0, grudge_delta=12.0, reason="mixed")
    c.commit()

    brief = trust_brief.relations_brief(c, limit=5)
    assert set(brief.keys()) == {
        "cohesion",
        "distribution",
        "top_coalitions",
        "top_polarizing",
        "dormant_ties",
        "civic_backing",
        "gossip_buzz",
    }
    assert brief["cohesion"]["living_pairs"] == 2
    assert brief["distribution"]["total_pairs"] == 2
    assert brief["top_coalitions"][0]["target_name"] == "Carol"
    assert brief["top_polarizing"][0]["name"] == "Carol"
    c.close()
