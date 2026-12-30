"""Tests for v4.39: WMNV radio Coalition Watch bulletin."""
from __future__ import annotations

from miniville import db as dbmod, radio, trust_ledger


def test_radio_bulletin_includes_coalition_watch():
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

    bul = radio.build_radio_civic_bulletin(conn)
    assert any(b.startswith("Coalition Watch:") and "clique pile-on" in b for b in bul["bulletins"])


def test_radio_bulletin_omits_coalition_when_empty():
    conn = dbmod.connect(":memory:")
    bul = radio.build_radio_civic_bulletin(conn)
    assert not any(b.startswith("Coalition Watch:") for b in bul["bulletins"])
