"""Tests for v4.38: relation_digest includes civic_backing summary and Backing line."""
from __future__ import annotations

from miniville import civic_guarantees, db as dbmod, relation_digest


def test_relation_digest_includes_civic_backing():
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
           ) VALUES (7, 'loan_cosign', 1, 2, 5000, 'Grace backed Ben'),
                    (8, 'peace_bond', 1, 2, 5000, 'Grace posted peace bond')"""
    )

    digest = relation_digest.build_relation_digest(conn)
    cb = digest["civic_backing"]
    assert cb is not None
    assert cb["loans_rescued"] == 1
    assert cb["peace_bonds_posted"] == 1
    assert cb["total_backed_cents"] == 10000

    rendered = relation_digest.format_relation_digest(digest)
    assert "Backing : 1 loan(s) rescued, 1 peace bond(s) ($100.00 backed)" in rendered


def test_relation_digest_omits_backing_when_none():
    conn = dbmod.connect(":memory:")
    digest = relation_digest.build_relation_digest(conn)
    assert digest["civic_backing"] is None
    assert "Backing :" not in relation_digest.format_relation_digest(digest)
