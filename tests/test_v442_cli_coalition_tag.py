"""Tests for v4.42: CLI relation-coalitions shows [clique pile-on] / [shared rival] tag."""
from __future__ import annotations

from types import SimpleNamespace

from miniville import cli, db as dbmod, trust_ledger


def test_cli_relation_coalitions_shows_clique_tag(tmp_path, capsys):
    db_path = tmp_path / "miniville.db"
    conn = dbmod.connect(str(db_path))
    trust_ledger.ensure_trust_schema(conn)
    for i, name in enumerate(("Ava", "Ben", "Cara"), start=1):
        conn.execute(
            """INSERT INTO agents(id, name, age, alive, is_child, occupation, standing)
               VALUES (?, ?, 32, 1, 0, 'clerk', 8)""",
            (i, name),
        )
        conn.execute(
            """INSERT INTO agent_state(agent_id, money_cents, place_id, activity, mood)
               VALUES (?, 50000, NULL, 'idle', 'calm')""",
            (i,),
        )
    trust_ledger.adjust_trust(conn, 1, 3, day=1, grudge_delta=18.0, reason="feud")
    trust_ledger.adjust_trust(conn, 2, 3, day=1, grudge_delta=16.0, reason="feud")
    cur = conn.execute(
        """INSERT INTO social_cliques(day, name, size, avg_affinity, avg_trust, summary)
           VALUES (5, 'Dockside Crew', 2, 70.0, 65.0, 'Dockside circle')"""
    )
    cid = cur.lastrowid
    conn.execute("INSERT INTO clique_members(clique_id, agent_id) VALUES (?, 1), (?, 2)", (cid, cid))
    conn.commit()
    conn.close()

    args = SimpleNamespace(db=str(db_path), limit=5, min_grudge=10.0)
    rc = cli.cmd_relation_coalitions(args)
    out = capsys.readouterr().out
    assert rc == 0
    assert "[clique pile-on]" in out
    assert "Ava + Ben vs Cara" in out
