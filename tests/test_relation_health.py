"""Tests for Social Cohesion, Polarization & Footprint Health Metrics (v1.23)."""
from __future__ import annotations

from miniville import coalitions, db as dbmod, relation_health, trust_ledger


def test_social_health_metrics_computes_cohesion_and_counts(tmp_path):
    p = tmp_path / "rh.db"
    c = dbmod.connect(p)
    ids = []
    for nm in ("A", "B", "C"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
        ids.append(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    a, b, d = ids

    for x, y in ((a, b), (b, d), (a, d)):
        c.execute(
            "INSERT INTO relationships (a_id, b_id, familiarity, affinity, label) VALUES (?, ?, 80, 75, 'friend')",
            (min(x, y), max(x, y)),
        )
    coalitions.recompute_coalitions(c, day=7, force=True)
    trust_ledger.adjust_trust(c, a, b, day=7, trust_delta=20, reason="friend")
    trust_ledger.adjust_trust(c, b, d, day=7, trust_delta=-10, grudge_delta=12, reason="slander")
    c.commit()

    m = relation_health.social_health_metrics(c)
    assert m["living_adults"] == 3
    assert m["clique_count"] == 1
    assert m["clique_coverage"] == 1.0
    assert m["grudge_pairs"] == 1
    assert m["strong_trust_pairs"] == 1
    assert m["table_rows"]["trust_scores"] == 2
    assert 0.0 <= m["cohesion_score"] <= 100.0
    c.close()
