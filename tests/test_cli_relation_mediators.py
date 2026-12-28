"""CLI smoke test for relation-mediators (v2.57)."""
from __future__ import annotations

import argparse

from miniville import cli, db as dbmod, trust_ledger


def test_cli_relation_mediators_prints_bridges(tmp_path, capsys):
    p = tmp_path / "cli_rmed.db"
    c = dbmod.connect(p)
    for nm in ("Alice", "Bob", "Carol"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
    trust_ledger.adjust_trust(c, 1, 3, day=3, trust_delta=20.0, reason="ally")
    trust_ledger.adjust_trust(c, 2, 3, day=3, trust_delta=10.0, reason="ally")
    c.commit()
    c.close()

    rc = cli.cmd_relation_mediators(
        argparse.Namespace(db=str(p), a_id=1, b_id=2, limit=5, min_trust=60.0)
    )
    assert rc == 0
    out = capsys.readouterr().out
    assert "Mediators for #1 & #2" in out
    assert "Carol" in out
    assert "bridge= 65.0" in out
