"""Tests for v5.00 leaderboard_summary in trust_leaderboard."""
from __future__ import annotations

from miniville import db as dbmod, trust_leaderboard, trust_ledger


def _add_adult(c, name: str) -> int:
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (name,))
    return int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])


def test_leaderboard_summary_computes_gap(tmp_path):
    p = tmp_path / "tl_v500.db"
    c = dbmod.connect(p)
    r, hero, villain = _add_adult(c, "Rater"), _add_adult(c, "Hero"), _add_adult(c, "Villain")
    trust_ledger.adjust_trust(c, r, hero, day=1, trust_delta=30.0, reason="helped")
    trust_ledger.adjust_trust(c, r, villain, day=1, trust_delta=-25.0, grudge_delta=20.0, reason="betrayed")
    c.commit()

    summ = trust_leaderboard.leaderboard_summary(c, limit=5)
    assert summ["top_trusted"]["name"] == "Hero"
    assert summ["top_distrusted"]["name"] == "Villain"
    assert summ["trust_gap"] == 55.0
    c.close()
