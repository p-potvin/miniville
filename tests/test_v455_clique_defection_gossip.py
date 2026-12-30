"""Tests for v4.55: clique defections emit negative gossip_items."""
from __future__ import annotations

from miniville import clique_defection, db as dbmod, trust_ledger


def test_clique_defection_emits_negative_gossip():
    conn = dbmod.connect(":memory:")
    trust_ledger.ensure_trust_schema(conn)
    for i, name in enumerate(("Alex", "Bo", "Cam"), start=1):
        conn.execute(
            """INSERT INTO agents(id, name, age, alive, is_child, occupation, standing)
               VALUES (?, ?, 30, 1, 0, 'clerk', 6)""",
            (i, name),
        )
    cur = conn.execute(
        """INSERT INTO social_cliques(day, name, size, avg_affinity, avg_trust, summary)
           VALUES (5, 'Harbor Circle', 3, 50.0, 50.0, 'Harbor members')"""
    )
    cid = cur.lastrowid
    conn.execute(
        "INSERT INTO clique_members(clique_id, agent_id) VALUES (?, 1), (?, 2), (?, 3)",
        (cid, cid, cid),
    )
    # Two peers hold strong grudges against Alex (1)
    trust_ledger.adjust_trust(conn, 1, 2, day=5, grudge_delta=25.0, reason="clash")
    trust_ledger.adjust_trust(conn, 1, 3, day=5, grudge_delta=25.0, reason="clash")

    res = clique_defection.daily_clique_exits(conn, day=6)
    assert res["exits"] == 1

    grow = conn.execute(
        "SELECT source_id, subject_id, clique_id, sentiment, reach_count, trust_delta, summary "
        "FROM gossip_items ORDER BY id DESC LIMIT 1"
    ).fetchone()
    assert grow is not None
    assert int(grow["subject_id"]) == 1
    assert int(grow["clique_id"]) == cid
    assert grow["sentiment"] == "negative"
    assert int(grow["reach_count"]) == 2
    assert float(grow["trust_delta"]) == -1.5
    assert "Alex left Harbor Circle" in grow["summary"]
