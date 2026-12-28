"""CLI smoke test for relation-reliability (v2.33)."""
from __future__ import annotations

import argparse

from miniville import cli, db as dbmod, trust_ledger


def test_cli_relation_reliability_prints_sections(tmp_path, capsys):
    p = tmp_path / "cli_rrel.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Alice', 30, 'F', 1, 0)")
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Bob', 35, 'M', 1, 0)")
    trust_ledger.adjust_trust(c, 1, 2, day=3, reliability_delta=12.0, reason="family_milestone")
    c.commit()
    c.close()

    rc = cli.cmd_relation_reliability(argparse.Namespace(db=str(p), limit=5))
    assert rc == 0
    out = capsys.readouterr().out
    assert "Most Reliable" in out
    assert "Least Reliable" in out
    assert "Bob" in out
