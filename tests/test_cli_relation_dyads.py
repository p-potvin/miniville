"""CLI smoke test for relation-dyads (v2.17)."""
from __future__ import annotations

import argparse

from miniville import cli, db as dbmod, trust_ledger


def test_cli_relation_dyads_prints_mutual_pairs(tmp_path, capsys):
    p = tmp_path / "cli_rdy.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Alice', 30, 'F', 1, 0)")
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Bob', 35, 'M', 1, 0)")
    trust_ledger.adjust_trust(c, 1, 2, day=4, trust_delta=12.0, reason="home_renovation")
    trust_ledger.adjust_trust(c, 2, 1, day=4, trust_delta=10.0, reason="home_renovation")
    c.commit()
    c.close()

    rc = cli.cmd_relation_dyads(argparse.Namespace(db=str(p), limit=5))
    assert rc == 0
    out = capsys.readouterr().out
    assert "Strongest Mutual Bonds" in out
    assert "Alice <-> Bob" in out
