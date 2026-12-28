"""CLI smoke test for relation-asymmetry (v2.41)."""
from __future__ import annotations

import argparse

from miniville import cli, db as dbmod, trust_ledger


def test_cli_relation_asymmetry_prints_gap(tmp_path, capsys):
    p = tmp_path / "cli_rasym.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Alice', 30, 'F', 1, 0)")
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Bob', 35, 'M', 1, 0)")
    trust_ledger.adjust_trust(c, 1, 2, day=4, trust_delta=22.0, reason="loyalty")
    trust_ledger.adjust_trust(c, 2, 1, day=4, trust_delta=-8.0, reason="suspicion")
    c.commit()
    c.close()

    rc = cli.cmd_relation_asymmetry(argparse.Namespace(db=str(p), limit=5, min_gap=15.0))
    assert rc == 0
    out = capsys.readouterr().out
    assert "gap=30.0" in out
    assert "more trusting: Alice" in out
