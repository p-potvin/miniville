"""CLI smoke test for relation-fragile (v2.81)."""
from __future__ import annotations

import argparse

from miniville import cli, db as dbmod, trust_ledger


def test_cli_relation_fragile_prints_gap(tmp_path, capsys):
    p = tmp_path / "cli_rfrag.db"
    c = dbmod.connect(p)
    for nm in ("Alice", "Bob"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
    trust_ledger.adjust_trust(c, 1, 2, day=3, trust_delta=20.0, reliability_delta=-10.0, reason="flake")
    c.commit()
    c.close()

    rc = cli.cmd_relation_fragile(
        argparse.Namespace(db=str(p), limit=5, min_trust=60.0, max_reliability=45.0)
    )
    assert rc == 0
    out = capsys.readouterr().out
    assert "Fragile Ties" in out
    assert "gap=30.0" in out
    assert "flake" in out
