"""Tests for v4.95 reliability_summary in trust_reliability."""
from __future__ import annotations

from miniville import db as dbmod, trust_ledger, trust_reliability


def _add_adult(c, name: str) -> int:
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (name,))
    return int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])


def test_reliability_summary_computes_spread(tmp_path):
    p = tmp_path / "tr_rel.db"
    c = dbmod.connect(p)
    r, rock, flake = _add_adult(c, "Rater"), _add_adult(c, "Rock"), _add_adult(c, "Flake")
    trust_ledger.adjust_trust(c, r, rock, day=1, reliability_delta=25.0, reason="steady")
    trust_ledger.adjust_trust(c, r, flake, day=1, reliability_delta=-20.0, reason="flaky")
    c.commit()

    summ = trust_reliability.reliability_summary(c, limit=5)
    assert summ["top_reliable"]["name"] == "Rock"
    assert summ["bottom_reliable"]["name"] == "Flake"
    assert summ["spread"] == 45.0
    c.close()
