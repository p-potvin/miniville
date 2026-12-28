"""Tests for SQLite trust_distribution histogram (v2.35)."""
from __future__ import annotations

from miniville import db as dbmod, trust_distribution, trust_ledger


def test_trust_histogram_buckets_and_grudge_count(tmp_path):
    p = tmp_path / "tdist.db"
    c = dbmod.connect(p)
    for nm in ("A", "B", "C", "D", "E"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
    trust_ledger.adjust_trust(c, 1, 2, day=1, trust_delta=-35.0, grudge_delta=15.0, reason="feud")   # 15 -> hostile
    trust_ledger.adjust_trust(c, 1, 3, day=1, trust_delta=-10.0, reason="snub")                       # 40 -> wary
    trust_ledger.adjust_trust(c, 1, 4, day=1, trust_delta=0.0, reason="chat")                         # 50 -> neutral
    trust_ledger.adjust_trust(c, 1, 5, day=1, trust_delta=20.0, reason="favor")                       # 70 -> trusted
    trust_ledger.adjust_trust(c, 2, 3, day=1, trust_delta=40.0, reason="kin")                         # 90 -> devoted
    c.commit()

    res = trust_distribution.trust_histogram(c)
    assert res["total_pairs"] == 5
    assert res["grudge_pairs"] == 1
    by_bucket = {b["bucket"]: b["count"] for b in res["buckets"]}
    assert by_bucket == {"hostile": 1, "wary": 1, "neutral": 1, "trusted": 1, "devoted": 1}
    c.close()
