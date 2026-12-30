"""Tests for v4.72 trust_trend and Trend Desk headline in gazette_brief."""
from __future__ import annotations

from miniville import db as dbmod, gazette_brief, gossip, trust_history, trust_ledger


def test_gazette_brief_includes_trust_trend(tmp_path):
    p = tmp_path / "gb_trend.db"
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

    brief = gazette_brief.build_civic_brief(c)
    assert brief["trust_trend"] is not None
    assert brief["trust_trend"]["days_recorded"] == 2
    assert brief["trust_trend"]["delta_cohesion"] > 0
    assert brief["trust_trend"]["latest_gossip_7d"] == 1
    assert any(h.startswith("Trend Desk: cohesion +") for h in brief["headlines"])
    c.close()
