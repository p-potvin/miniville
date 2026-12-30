"""Tests for v4.46: /api/town/crisis-pulse exposes top_coalition."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import db as dbmod, trust_ledger
from miniville.ui.server import create_app


def test_crisis_pulse_returns_top_coalition(tmp_path):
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

    client = TestClient(create_app(str(db_path)))
    resp = client.get("/api/town/crisis-pulse")
    assert resp.status_code == 200
    data = resp.json()
    assert data["top_coalition"] is not None
    assert data["top_coalition"]["same_clique"] is True
    assert data["top_coalition"]["target_id"] == 3
