"""CLI smoke test for relation-brief (v2.69)."""
from __future__ import annotations

import argparse

from miniville import cli, db as dbmod, trust_ledger


def test_cli_relation_brief_prints_unified_summary(tmp_path, capsys):
    p = tmp_path / "cli_rbrief.db"
    c = dbmod.connect(p)
    for nm in ("Alice", "Bob", "Carol"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
    trust_ledger.adjust_trust(c, 1, 3, day=2, trust_delta=-18.0, grudge_delta=14.0, reason="feud")
    trust_ledger.adjust_trust(c, 2, 3, day=2, trust_delta=18.0, grudge_delta=11.0, reason="mixed")
    c.commit()
    c.close()

    rc = cli.cmd_relation_brief(argparse.Namespace(db=str(p), limit=5))
    assert rc == 0
    out = capsys.readouterr().out
    assert "Relations Brief" in out
    assert "lead target: Carol" in out
    assert "Most polarizing: Carol" in out
