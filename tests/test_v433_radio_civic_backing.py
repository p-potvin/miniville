"""Tests for v4.33: WMNV radio Civic Backing bulletin from civic_guarantees."""
from __future__ import annotations

from miniville import civic_guarantees, db as dbmod, radio


def test_radio_bulletin_includes_latest_civic_guarantee():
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
           ) VALUES (7, 'loan_cosign', 1, 2, 5000,
                     'Grace backed $50.00 on Ben''s loan from Liam, preventing default')"""
    )

    bul = radio.build_radio_civic_bulletin(conn)
    assert any(b.startswith("Civic Backing:") and "Grace backed" in b for b in bul["bulletins"])


def test_radio_bulletin_skips_fragile_strain_only():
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
           ) VALUES (7, 'fragile_strain', 1, 2, 0, 'Grace''s confidence strained')"""
    )

    bul = radio.build_radio_civic_bulletin(conn)
    assert not any(b.startswith("Civic Backing:") for b in bul["bulletins"])
