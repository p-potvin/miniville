"""Tests for v4.40: TV ticker COALITION alert for same_clique pile-ons."""
from __future__ import annotations

from miniville import db as dbmod, trust_ledger, tv


def test_tv_ticker_includes_same_clique_coalition():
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

    items = tv._broadcast_ticker(conn, 10 * 48)
    matches = [it for it in items if it.get("kind") == "coalition"]
    assert len(matches) == 1
    assert matches[0]["badge"] == "⚔️ COALITION"
    assert matches[0]["agent_id"] == 3
    assert "clique pile-on" in matches[0]["text"]
