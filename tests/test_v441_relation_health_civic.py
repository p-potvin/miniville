"""Tests for v4.41: relation_health tracks civic_guarantees and court_cases counts."""
from __future__ import annotations

from miniville import civic_guarantees, courts, db as dbmod, relation_health


def test_relation_health_reports_guarantees_and_courts():
    conn = dbmod.connect(":memory:")
    civic_guarantees.ensure_civic_guarantees_schema(conn)
    courts.ensure_courts_schema(conn)
    conn.execute(
        """INSERT INTO agents(id, name, age, alive, is_child, occupation, standing)
           VALUES (1, 'Grace', 40, 1, 0, 'baker', 12),
                  (2, 'Ben', 32, 1, 0, 'clerk', 4)"""
    )
    conn.execute(
        """INSERT INTO civic_guarantees(
               day, kind, guarantor_id, beneficiary_id, amount_cents, summary
           ) VALUES (1, 'loan_cosign', 1, 2, 5000, 'old guarantee'),
                    (20, 'peace_bond', 1, 2, 5000, 'recent peace bond')"""
    )
    conn.execute(
        """INSERT INTO court_cases(
               day, year, kind, plaintiff_id, defendant_id, judge_id,
               jury_count, verdict, restitution_cents, fine_cents, summary
           ) VALUES (20, 1, 'civil', 1, 2, 1, 2, 'mediated_settlement', 0, 0, 'settled')"""
    )

    m = relation_health.social_health_metrics(conn)
    assert m["guarantees_7d"] == 1
    assert m["table_rows"]["civic_guarantees"] == 2
    assert m["table_rows"]["court_cases"] == 1
