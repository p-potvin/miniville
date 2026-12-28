"""CLI smoke test for relation-pair (v2.29)."""
from __future__ import annotations

import argparse

from miniville import cli, db as dbmod, trust_ledger


def test_cli_relation_pair_prints_bidirectional_trust(tmp_path, capsys):
    p = tmp_path / "cli_rp.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Alice', 30, 'F', 1, 0)")
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Bob', 35, 'M', 1, 0)")
    trust_ledger.adjust_trust(c, 1, 2, day=6, trust_delta=10.0, reason="pet_sitting")
    c.commit()
    c.close()

    rc = cli.cmd_relation_pair(argparse.Namespace(db=str(p), a_id=1, b_id=2))
    assert rc == 0
    out = capsys.readouterr().out
    assert "Alice (#1) <-> Bob (#2)" in out
    assert "pet_sitting" in out
