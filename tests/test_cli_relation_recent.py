"""CLI smoke test for relation-recent (v2.21)."""
from __future__ import annotations

import argparse

from miniville import cli, db as dbmod, trust_ledger


def test_cli_relation_recent_prints_changes(tmp_path, capsys):
    p = tmp_path / "cli_rrc.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Alice', 30, 'F', 1, 0)")
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Bob', 35, 'M', 1, 0)")
    trust_ledger.adjust_trust(c, 1, 2, day=7, trust_delta=9.0, reason="theater_ensemble")
    c.commit()
    c.close()

    rc = cli.cmd_relation_recent(argparse.Namespace(db=str(p), limit=5, min_day=0))
    assert rc == 0
    out = capsys.readouterr().out
    assert "theater_ensemble" in out
    assert "Alice -> Bob" in out
