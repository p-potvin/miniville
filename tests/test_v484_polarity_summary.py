"""Tests for v4.84 polarity_summary in trust_polarity."""
from __future__ import annotations

from miniville import db as dbmod, trust_ledger, trust_polarity


def _add_adult(c, name: str) -> int:
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (name,))
    return int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])


def test_polarity_summary_counts_high_spread(tmp_path):
    p = tmp_path / "tp_v484.db"
    c = dbmod.connect(p)
    tgt, r1, r2 = _add_adult(c, "Mayor"), _add_adult(c, "Fan"), _add_adult(c, "Critic")
    trust_ledger.adjust_trust(c, r1, tgt, day=1, trust_delta=35.0, reason="loyal")
    trust_ledger.adjust_trust(c, r2, tgt, day=1, trust_delta=-25.0, reason="critic")
    c.commit()

    summ = trust_polarity.polarity_summary(c, limit=10)
    assert summ["total"] == 1
    assert summ["high_spread_count"] == 1
    assert summ["most_polarizing"]["name"] == "Mayor"
    assert summ["most_polarizing"]["spread"] == 60.0
    c.close()
