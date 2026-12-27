"""CLI smoke test for relation-reasons (v2.09)."""
from __future__ import annotations

import argparse

from miniville import cli, db as dbmod, trust_ledger


def test_cli_relation_reasons_prints_table(tmp_path, capsys):
    p = tmp_path / "cli_rr.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('A', 30, 'F', 1, 0)")
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('B', 30, 'M', 1, 0)")
    trust_ledger.adjust_trust(c, 1, 2, day=5, trust_delta=2.5, reason="harvest_share")
    c.commit()
    c.close()

    rc = cli.cmd_relation_reasons(argparse.Namespace(db=str(p), limit=10))
    assert rc == 0
    out = capsys.readouterr().out
    assert "harvest_share" in out
    assert "pairs=   1" in out
