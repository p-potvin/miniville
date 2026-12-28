"""CLI smoke test for relation-dormant (v2.65)."""
from __future__ import annotations

import argparse

from miniville import cli, db as dbmod, trust_ledger


def test_cli_relation_dormant_prints_idle_days(tmp_path, capsys):
    p = tmp_path / "cli_rdorm.db"
    c = dbmod.connect(p)
    for nm in ("Alice", "Bob", "Carol"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
    trust_ledger.adjust_trust(c, 1, 2, day=2, trust_delta=12.0, reason="old_favor")
    trust_ledger.adjust_trust(c, 1, 3, day=22, trust_delta=4.0, reason="fresh")
    c.commit()
    c.close()

    rc = cli.cmd_relation_dormant(
        argparse.Namespace(db=str(p), limit=5, min_age_days=14, current_day=None)
    )
    assert rc == 0
    out = capsys.readouterr().out
    assert "Dormant Trust Ties" in out
    assert "idle=20d" in out
    assert "old_favor" in out
