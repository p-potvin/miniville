"""Tests for v4.66 Trust Trend bulletin on WMNV 94.3 FM radio."""
from __future__ import annotations

from miniville import db as dbmod, gossip, radio, trust_history, trust_ledger


def test_radio_bulletins_include_trust_trend(tmp_path):
    p = tmp_path / "radio_trend.db"
    c = dbmod.connect(p)
    ids = []
    for nm in ("Alice", "Bob"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
        ids.append(int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]))
    a, b = ids

    gossip.ensure_gossip_schema(c)
    trust_ledger.adjust_trust(c, a, b, day=1, trust_delta=-10, grudge_delta=10, reason="spat")
    trust_history.record_daily_snapshot(c, day=1)

    c.execute(
        "INSERT INTO gossip_items (day, source_id, subject_id, sentiment, reach_count, trust_delta, summary) VALUES (2, ?, ?, 'positive', 1, 1.0, 'Peace')",
        (a, b),
    )
    trust_ledger.adjust_trust(c, a, b, day=2, trust_delta=20, grudge_delta=-10, reason="truce")
    trust_history.record_daily_snapshot(c, day=2)
    c.commit()

    res = radio.build_radio_civic_bulletin(c)
    assert any(
        b.startswith("Trust Trend: cohesion +") and "over 2d (1 gossip 7d, 0 boycott(s))." in b
        for b in res["bulletins"]
    )
    c.close()
