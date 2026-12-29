"""CLI smoke test for relation-hotspots (v2.73)."""
from __future__ import annotations

import argparse

from miniville import cli, db as dbmod, trust_ledger


def test_cli_relation_hotspots_marks_mutual_feud(tmp_path, capsys):
    p = tmp_path / "cli_rhot.db"
    c = dbmod.connect(p)
    for nm in ("Alice", "Bob"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (nm,))
    trust_ledger.adjust_trust(c, 1, 2, day=3, grudge_delta=15.0, reason="feud")
    trust_ledger.adjust_trust(c, 2, 1, day=3, grudge_delta=12.0, reason="feud")
    c.commit()
    c.close()

    rc = cli.cmd_relation_hotspots(argparse.Namespace(db=str(p), limit=5, min_grudge=10.0))
    assert rc == 0
    out = capsys.readouterr().out
    assert "Feud Hotspots" in out
    assert "[MUTUAL]" in out
    assert "heat=27.0" in out
