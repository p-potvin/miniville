"""CLI smoke test for relation-isolated (v2.85)."""
from __future__ import annotations

import argparse

from miniville import cli, db as dbmod, trust_ledger


def test_cli_relation_isolated_prints_counts(tmp_path, capsys):
    p = tmp_path / "cli_riso.db"
    c = dbmod.connect(p)
    for nm in ("Alice", "Bob"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
    trust_ledger.adjust_trust(c, 2, 1, day=3, trust_delta=15.0, reason="ally")
    c.commit()
    c.close()

    rc = cli.cmd_relation_isolated(argparse.Namespace(db=str(p), limit=5, min_trust=55.0))
    assert rc == 0
    out = capsys.readouterr().out
    assert "Isolated Residents" in out
    assert "allies= 0" in out
    assert "Bob" in out
