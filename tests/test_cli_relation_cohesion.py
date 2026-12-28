"""CLI smoke test for relation-cohesion (v2.49)."""
from __future__ import annotations

import argparse

from miniville import cli, db as dbmod, trust_ledger


def test_cli_relation_cohesion_prints_pulse(tmp_path, capsys):
    p = tmp_path / "cli_rcoh.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Alice', 30, 'F', 1, 0)")
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Bob', 35, 'M', 1, 0)")
    trust_ledger.adjust_trust(c, 1, 2, day=3, trust_delta=15.0, reliability_delta=10.0, reason="favor")
    c.commit()
    c.close()

    rc = cli.cmd_relation_cohesion(argparse.Namespace(db=str(p)))
    assert rc == 0
    out = capsys.readouterr().out
    assert "Town Cohesion Pulse:" in out
    assert "high_trust=100.0%" in out
