"""Tests for v4.37: gazette_brief surfaces top_coalition and Coalition Desk headline."""
from __future__ import annotations

from miniville import db as dbmod, gazette_brief, trust_ledger


def test_gazette_brief_includes_same_clique_coalition():
    conn = dbmod.connect(":memory:")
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

    brief = gazette_brief.build_civic_brief(conn)
    assert brief["top_coalition"] is not None
    assert brief["top_coalition"]["same_clique"] is True
    assert brief["top_coalition"]["target_id"] == 3
    assert any(h.startswith("Coalition Desk:") and "clique pile-on" in h for h in brief["headlines"])
