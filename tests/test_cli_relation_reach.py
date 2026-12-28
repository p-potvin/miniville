"""CLI smoke test for relation-reach (v2.45)."""
from __future__ import annotations

import argparse

from miniville import cli, db as dbmod, trust_ledger


def test_cli_relation_reach_prints_connectors(tmp_path, capsys):
    p = tmp_path / "cli_rrch.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Alice', 30, 'F', 1, 0)")
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Bob', 35, 'M', 1, 0)")
    trust_ledger.adjust_trust(c, 1, 2, day=5, trust_delta=15.0, reason="favor")
    c.commit()
    c.close()

    rc = cli.cmd_relation_reach(argparse.Namespace(db=str(p), limit=5, min_trust=60.0))
    assert rc == 0
    out = capsys.readouterr().out
    assert "Social Reach" in out
    assert "allies=  1" in out
