"""Tests for v4.62 multi-day trend line in relation_digest."""
from __future__ import annotations

from miniville import db as dbmod, gossip, relation_digest, trust_history, trust_ledger


def test_relation_digest_includes_trend_when_history_has_two_days(tmp_path):
    p = tmp_path / "rd_trend.db"
    c = dbmod.connect(p)
    ids = []
    for nm in ("Alice", "Bob"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
        ids.append(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    a, b = ids

    gossip.ensure_gossip_schema(c)
    trust_ledger.adjust_trust(c, a, b, day=1, trust_delta=-10, grudge_delta=10, reason="spat")
    trust_history.record_daily_snapshot(c, day=1)

    c.execute(
        """INSERT INTO gossip_items
           (day, source_id, subject_id, sentiment, reach_count, trust_delta, summary)
           VALUES (2, ?, ?, 'positive', 1, 1.0, 'Made peace')""",
        (a, b),
    )
    trust_ledger.adjust_trust(c, a, b, day=2, trust_delta=20, grudge_delta=-10, reason="truce")
    trust_history.record_daily_snapshot(c, day=2)
    c.commit()

    d = relation_digest.build_relation_digest(c)
    assert d["trend"] is not None
    assert d["trend"]["days_recorded"] == 2
    assert d["trend"]["delta_cohesion"] > 0
    assert d["trend"]["latest_gossip_7d"] == 1
    assert d["trend"]["latest_boycotts"] == 0

    txt = relation_digest.format_relation_digest(d)
    assert "Trend   : +" in txt
    assert "over 2d | Gossip 7d: 1 | Boycotts: 0" in txt
    c.close()
