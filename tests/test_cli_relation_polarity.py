"""CLI smoke test for relation-polarity (v2.53)."""
from __future__ import annotations

import argparse

from miniville import cli, db as dbmod, trust_ledger


def test_cli_relation_polarity_prints_spread(tmp_path, capsys):
    p = tmp_path / "cli_rpol.db"
    c = dbmod.connect(p)
    for nm in ("Alice", "Bob", "Carol"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
    trust_ledger.adjust_trust(c, 1, 3, day=3, trust_delta=25.0, reason="ally")
    trust_ledger.adjust_trust(c, 2, 3, day=3, trust_delta=-15.0, reason="rival")
    c.commit()
    c.close()

    rc = cli.cmd_relation_polarity(argparse.Namespace(db=str(p), limit=5, min_raters=2))
    assert rc == 0
    out = capsys.readouterr().out
    assert "Polarizing Residents" in out
    assert "Carol" in out
    assert "spread= 40.0" in out
