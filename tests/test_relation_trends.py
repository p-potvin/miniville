"""Tests for Cohesion & Trust Trend Calculator (v1.67)."""
from __future__ import annotations

from miniville import db as dbmod, relation_trends


def test_compute_relation_trend_detects_warming(tmp_path):
    p = tmp_path / "rt.db"
    c = dbmod.connect(p)
    c.execute(
        "INSERT INTO social_health_log (day, cohesion_score, avg_trust, avg_reliability, grudge_ratio, polarization_index, clique_count, clique_coverage) VALUES (1, 50.0, 48.0, 50.0, 0.2, 1.0, 1, 0.3)"
    )
    c.execute(
        "INSERT INTO social_health_log (day, cohesion_score, avg_trust, avg_reliability, grudge_ratio, polarization_index, clique_count, clique_coverage) VALUES (10, 62.0, 58.0, 55.0, 0.1, 0.5, 2, 0.5)"
    )
    c.commit()

    t = relation_trends.compute_relation_trend(c, window_days=14)
    assert t["samples"] == 2
    assert t["cohesion_delta"] == 12.0
    assert t["avg_trust_delta"] == 10.0
    assert t["trend"] == "warming"
    c.close()
