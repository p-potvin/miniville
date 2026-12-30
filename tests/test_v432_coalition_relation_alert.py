"""Tests for v4.32: same_clique pile-on coalition surfaced in relation_alerts."""
from __future__ import annotations

from miniville import db as dbmod, relation_alerts, trust_ledger


def _seed(conn):
    for i, name in enumerate(("Ava", "Ben", "Cara", "Dan"), start=1):
        conn.execute(
            """INSERT INTO agents(id, name, age, alive, is_child, occupation, standing)
               VALUES (?, ?, 30, 1, 0, 'clerk', 5)""",
            (i, name),
        )
        conn.execute(
            """INSERT INTO agent_state(agent_id, money_cents, place_id, activity, mood)
               VALUES (?, 50000, NULL, 'idle', 'calm')""",
            (i,),
        )
    trust_ledger.ensure_trust_schema(conn)


def test_relation_alerts_prioritizes_same_clique_coalition():
    conn = dbmod.connect(":memory:")
    _seed(conn)
    # Higher combined grudge NOT in same clique: (1, 2) -> 4
    trust_ledger.adjust_trust(conn, 1, 4, day=1, grudge_delta=20.0, reason="feud")
    trust_ledger.adjust_trust(conn, 2, 4, day=1, grudge_delta=20.0, reason="feud")
    # Slightly lower combined grudge IN same clique: (2, 3) -> 4
    trust_ledger.adjust_trust(conn, 3, 4, day=1, grudge_delta=15.0, reason="feud")

    cur = conn.execute(
        """INSERT INTO social_cliques(day, name, size, avg_affinity, avg_trust, summary)
           VALUES (5, 'Night Owls', 2, 70.0, 65.0, 'Night Owls circle')"""
    )
    cid = cur.lastrowid
    conn.execute("INSERT INTO clique_members(clique_id, agent_id) VALUES (?, ?)", (cid, 2))
    conn.execute("INSERT INTO clique_members(clique_id, agent_id) VALUES (?, ?)", (cid, 3))

    out = relation_alerts.relation_storylines(conn)
    coal = out["top_coalition"]
    assert coal is not None
    assert coal["same_clique"] is True
    assert {coal["a_id"], coal["b_id"]} == {2, 3}
    assert coal["target_id"] == 4
    assert any("clique pile-on" in h and "Coalition:" in h for h in out["headlines"])


def test_relation_alerts_no_coalition_when_empty():
    conn = dbmod.connect(":memory:")
    _seed(conn)
    out = relation_alerts.relation_storylines(conn)
    assert out["top_coalition"] is None
    assert not any(h.startswith("Coalition:") for h in out["headlines"])
