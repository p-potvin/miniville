"""Tests for v4.54: CLI relation-dossier prints gossip rep and civic/court counts."""
from __future__ import annotations

from types import SimpleNamespace

from miniville import civic_guarantees, cli, courts, db as dbmod, gossip


def test_cli_relation_dossier_prints_rep_and_civic(tmp_path, capsys):
    db_path = tmp_path / "miniville.db"
    conn = dbmod.connect(str(db_path))
    civic_guarantees.ensure_civic_guarantees_schema(conn)
    courts.ensure_courts_schema(conn)
    gossip.ensure_gossip_schema(conn)
    conn.execute(
        """INSERT INTO agents(id, name, age, alive, is_child, occupation, standing)
           VALUES (1, 'Grace', 40, 1, 0, 'baker', 12),
                  (2, 'Ben', 32, 1, 0, 'clerk', 4)"""
    )
    conn.execute(
        """INSERT INTO gossip_items(day, source_id, subject_id, sentiment, reach_count, trust_delta, summary)
           VALUES (5, 2, 1, 'positive', 2, 2.0, 'Grace helped'),
                  (6, 2, 1, 'positive', 1, 1.5, 'Grace repaid'),
                  (7, 2, 1, 'negative', 1, -1.0, 'Minor spat')"""
    )
    conn.execute(
        """INSERT INTO civic_guarantees(day, kind, guarantor_id, beneficiary_id, amount_cents, summary)
           VALUES (8, 'loan_cosign', 1, 2, 5000, 'Grace backed Ben')"""
    )
    conn.execute(
        """INSERT INTO court_cases(
               day, year, kind, plaintiff_id, defendant_id, judge_id,
               jury_count, verdict, restitution_cents, fine_cents, summary
           ) VALUES (9, 1, 'civil', 1, 2, 1, 2, 'mediated_settlement', 0, 0, 'settled')"""
    )
    conn.commit()
    conn.close()

    args = SimpleNamespace(db=str(db_path), agent_id=1, limit=5)
    rc = cli.cmd_relation_dossier(args)
    out = capsys.readouterr().out
    assert rc == 0
    assert "Gossip rep: +2 / -1 (net +1)" in out
    assert "Civic/Court: 1 guarantee(s), 1 court case(s)" in out
