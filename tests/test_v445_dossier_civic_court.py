"""Tests for v4.45: trust_profile.resident_dossier includes civic_guarantees and court_history."""
from __future__ import annotations

from miniville import civic_guarantees, courts, db as dbmod, trust_profile


def test_resident_dossier_includes_civic_and_court_history():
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
           ) VALUES (10, 'loan_cosign', 1, 2, 5000, 'Grace backed Ben')"""
    )
    conn.execute(
        """INSERT INTO court_cases(
               day, year, kind, plaintiff_id, defendant_id, judge_id,
               jury_count, verdict, restitution_cents, fine_cents, summary
           ) VALUES (12, 1, 'civil', 1, 2, 1, 2, 'mediated_settlement', 0, 0, 'settled')"""
    )

    d = trust_profile.resident_dossier(conn, 1, limit=5)
    assert d is not None
    assert len(d["civic_guarantees"]) == 1
    assert d["civic_guarantees"][0]["role"] == "guarantor"
    assert len(d["court_history"]) == 1
    assert d["court_history"][0]["role"] == "judge"

    d2 = trust_profile.resident_dossier(conn, 2, limit=5)
    assert d2["civic_guarantees"][0]["role"] == "beneficiary"
    assert d2["court_history"][0]["role"] == "defendant"
