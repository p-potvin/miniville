"""Tests for v4.99 positive gossip_items emitted on bond_milestones."""
from __future__ import annotations

from miniville import db as dbmod, trust_ledger, trust_milestones


def _add_adult(c, name: str) -> int:
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (name,))
    return int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])


def test_bond_milestone_emits_positive_gossip(tmp_path):
    p = tmp_path / "tm_v499.db"
    c = dbmod.connect(p)
    a, b = _add_adult(c, "Alice"), _add_adult(c, "Bob")
    trust_ledger.adjust_trust(c, a, b, day=1, trust_delta=35.0, reason="loyal")
    trust_ledger.adjust_trust(c, b, a, day=1, trust_delta=35.0, reason="loyal")
    c.commit()

    res = trust_milestones.daily_bond_milestones(c, day=2)
    c.commit()
    assert res["recorded"] == 1

    row = c.execute(
        "SELECT source_id, subject_id, sentiment, reach_count, trust_delta, summary FROM gossip_items"
    ).fetchone()
    assert row is not None
    assert row["source_id"] == a and row["subject_id"] == b
    assert row["sentiment"] == "positive"
    assert row["reach_count"] == 2 and row["trust_delta"] == 1.5
    assert "Alice" in row["summary"] and "Bob" in row["summary"]
    c.close()
