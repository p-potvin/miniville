"""Tests for v4.56: trust_brief includes civic_backing and gossip_buzz."""
from __future__ import annotations

from miniville import civic_guarantees, db as dbmod, gossip, trust_brief


def test_trust_brief_includes_civic_backing_and_gossip_buzz():
    conn = dbmod.connect(":memory:")
    civic_guarantees.ensure_civic_guarantees_schema(conn)
    gossip.ensure_gossip_schema(conn)
    conn.execute(
        """INSERT INTO agents(id, name, age, alive, is_child, occupation, standing)
           VALUES (1, 'Grace', 40, 1, 0, 'baker', 12),
                  (2, 'Ben', 32, 1, 0, 'clerk', 4)"""
    )
    conn.execute(
        """INSERT INTO civic_guarantees(day, kind, guarantor_id, beneficiary_id, amount_cents, summary)
           VALUES (10, 'loan_cosign', 1, 2, 5000, 'Grace backed Ben')"""
    )
    conn.execute(
        """INSERT INTO gossip_items(day, source_id, subject_id, sentiment, reach_count, trust_delta, summary)
           VALUES (10, 2, 1, 'positive', 3, 2.0, 'Grace backed Ben')"""
    )

    brief = trust_brief.relations_brief(conn, limit=3)
    assert brief["civic_backing"]["loans_rescued"] == 1
    assert brief["civic_backing"]["total_backed_cents"] == 5000
    assert len(brief["gossip_buzz"]) == 1
    assert brief["gossip_buzz"][0]["agent_id"] == 1
    assert brief["gossip_buzz"][0]["tone"] == "praised"
