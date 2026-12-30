"""Tests for v4.57: relation_stats includes civic_guarantees, court_cases, boycotts, hardship_events."""
from __future__ import annotations

from miniville import civic_guarantees, courts, db as dbmod, relation_stats


def test_relation_stats_counts_civic_and_friction_tables():
    conn = dbmod.connect(":memory:")
    civic_guarantees.ensure_civic_guarantees_schema(conn)
    courts.ensure_courts_schema(conn)
    conn.execute(
        """INSERT INTO agents(id, name, age, alive, is_child, occupation, standing)
           VALUES (1, 'Grace', 40, 1, 0, 'baker', 12),
                  (2, 'Ben', 32, 1, 0, 'clerk', 4)"""
    )
    conn.execute(
        """INSERT INTO civic_guarantees(day, kind, guarantor_id, beneficiary_id, amount_cents, summary)
           VALUES (10, 'loan_cosign', 1, 2, 5000, 'backed')"""
    )
    conn.execute(
        """INSERT INTO court_cases(
               day, year, kind, plaintiff_id, defendant_id, judge_id,
               jury_count, verdict, restitution_cents, fine_cents, summary
           ) VALUES (10, 1, 'civil', 1, 2, 1, 2, 'mediated_settlement', 0, 0, 'settled')"""
    )

    stats = relation_stats.relational_table_counts(conn)
    tbls = stats["tables"]
    assert "boycotts" in tbls
    assert "hardship_events" in tbls
    assert tbls["civic_guarantees"] == 1
    assert tbls["court_cases"] == 1
    assert stats["total_rows"] >= 2
