"""CLI smoke test for relation-grudges (v2.25)."""
from __future__ import annotations

import argparse

from miniville import cli, db as dbmod, trust_ledger


def test_cli_relation_grudges_prints_feud_tag(tmp_path, capsys):
    p = tmp_path / "cli_rg.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Alice', 30, 'F', 1, 0)")
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Bob', 35, 'M', 1, 0)")
    trust_ledger.adjust_trust(c, 1, 2, day=7, trust_delta=-9.0, grudge_delta=15.0, reason="election_rivalry")
    trust_ledger.adjust_trust(c, 2, 1, day=7, trust_delta=-8.0, grudge_delta=12.0, reason="election_rivalry")
    c.commit()
    c.close()

    rc = cli.cmd_relation_grudges(argparse.Namespace(db=str(p), limit=5, min_grudge=10.0))
    assert rc == 0
    out = capsys.readouterr().out
    assert "FEUD" in out
    assert "Alice -> Bob" in out
