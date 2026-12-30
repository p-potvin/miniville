"""Tests for v4.89 trust gap alert on TV ticker."""
from __future__ import annotations

from miniville import db as dbmod, trust_ledger, tv


def _add_adult(c, name: str) -> int:
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (name,))
    return int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])


def test_tv_ticker_shows_trust_gap_alert(tmp_path):
    p = tmp_path / "tv_gap.db"
    c = dbmod.connect(p)
    a, b = _add_adult(c, "Alice"), _add_adult(c, "Bob")
    trust_ledger.adjust_trust(c, a, b, day=1, trust_delta=30.0, reason="loyal")
    trust_ledger.adjust_trust(c, b, a, day=1, trust_delta=-10.0, grudge_delta=12.0, reason="resent")
    c.commit()

    items = tv._broadcast_ticker(c, tick=48)
    hits = [it for it in items if it.get("kind") == "trust_gap"]
    assert len(hits) == 1
    assert hits[0]["badge"] == "⚠️ TRUST GAP"
    assert "Alice trusts Bob" in hits[0]["text"]
    c.close()
