"""CLI smoke test for relation-distribution (v2.37)."""
from __future__ import annotations

import argparse

from miniville import cli, db as dbmod, trust_ledger


def test_cli_relation_distribution_prints_histogram(tmp_path, capsys):
    p = tmp_path / "cli_rdist.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Alice', 30, 'F', 1, 0)")
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Bob', 35, 'M', 1, 0)")
    trust_ledger.adjust_trust(c, 1, 2, day=3, trust_delta=15.0, reason="favor")
    c.commit()
    c.close()

    rc = cli.cmd_relation_distribution(argparse.Namespace(db=str(p)))
    assert rc == 0
    out = capsys.readouterr().out
    assert "Trust Distribution (1 living pairs" in out
    assert "trusted" in out
