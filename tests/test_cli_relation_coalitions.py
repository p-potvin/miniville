"""CLI smoke test for relation-coalitions (v2.61)."""
from __future__ import annotations

import argparse

from miniville import cli, db as dbmod, trust_ledger


def test_cli_relation_coalitions_prints_shared_rivals(tmp_path, capsys):
    p = tmp_path / "cli_rcoal.db"
    c = dbmod.connect(p)
    for nm in ("Alice", "Bob", "Carol"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
    trust_ledger.adjust_trust(c, 1, 3, day=3, grudge_delta=15.0, reason="feud")
    trust_ledger.adjust_trust(c, 2, 3, day=3, grudge_delta=11.0, reason="feud")
    c.commit()
    c.close()

    rc = cli.cmd_relation_coalitions(argparse.Namespace(db=str(p), limit=5, min_grudge=10.0))
    assert rc == 0
    out = capsys.readouterr().out
    assert "Shared-Rival Coalitions" in out
    assert "Alice + Bob vs Carol" in out
    assert "combined=26.0" in out
