"""Tests for v4.48: social_influence rewards civic_guarantees and fire_brigade rescues."""
from __future__ import annotations

from miniville import civic_guarantees, db as dbmod, social_influence


def test_social_pillars_include_civic_backings_and_rescues():
    conn = dbmod.connect(":memory:")
    civic_guarantees.ensure_civic_guarantees_schema(conn)
    conn.execute(
        """INSERT INTO agents(id, name, age, alive, is_child, occupation, standing)
           VALUES (1, 'Grace', 40, 1, 0, 'baker', 12),
                  (2, 'Ben', 32, 1, 0, 'clerk', 4)"""
    )
    conn.execute(
        """INSERT INTO civic_guarantees(
               day, kind, guarantor_id, beneficiary_id, amount_cents, summary
           ) VALUES (10, 'loan_cosign', 1, 2, 5000, 'backed loan'),
                    (11, 'peace_bond', 1, 2, 5000, 'peace bond'),
                    (12, 'fragile_strain', 1, 2, 0, 'ignored strain')"""
    )
    conn.execute(
        """INSERT INTO fire_brigade(
               agent_id, district, role, drills_completed, rescues_count, joined_tick
           ) VALUES (1, 'Downtown', 'captain', 3, 2, 0)"""
    )

    pillars = social_influence.top_social_pillars(conn, limit=5)
    assert len(pillars) == 1
    p = pillars[0]
    assert p["agent_id"] == 1
    assert p["civic_backings"] == 2
    assert p["brigade_rescues"] == 2
    # 2 * 3.0 + 2 * 2.5 = 11.0
    assert p["social_capital"] == 11.0
