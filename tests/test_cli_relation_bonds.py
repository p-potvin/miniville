"""CLI smoke test for relation-bonds (v2.77)."""
from __future__ import annotations

import argparse

from miniville import cli, db as dbmod, trust_ledger


def test_cli_relation_bonds_prints_strength(tmp_path, capsys):
    p = tmp_path / "cli_rbond.db"
    c = dbmod.connect(p)
    for nm in ("Alice", "Bob"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
    trust_ledger.adjust_trust(c, 1, 2, day=3, trust_delta=20.0, reliability_delta=10.0, reason="ally")
    trust_ledger.adjust_trust(c, 2, 1, day=3, trust_delta=20.0, reliability_delta=10.0, reason="ally")
    c.commit()
    c.close()

    rc = cli.cmd_relation_bonds(
        argparse.Namespace(db=str(p), limit=5, min_trust=65.0, max_grudge=5.0)
    )
    assert rc == 0
    out = capsys.readouterr().out
    assert "Mutual Bonds" in out
    assert "Alice <-> Bob" in out
    assert "strength=100.0" in out
