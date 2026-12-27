"""CLI smoke test for relation-leaderboard (v2.13)."""
from __future__ import annotations

import argparse

from miniville import cli, db as dbmod, trust_ledger


def test_cli_relation_leaderboard_prints_both_sections(tmp_path, capsys):
    p = tmp_path / "cli_rlb.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Alice', 30, 'F', 1, 0)")
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Bob', 35, 'M', 1, 0)")
    trust_ledger.adjust_trust(c, 1, 2, day=4, trust_delta=12.0, reason="pet_sitting")
    c.commit()
    c.close()

    rc = cli.cmd_relation_leaderboard(argparse.Namespace(db=str(p), limit=5))
    assert rc == 0
    out = capsys.readouterr().out
    assert "Most Trusted" in out
    assert "Highest Grudges" in out
    assert "Bob" in out
