"""Tests for v4.36: court verdicts emit gossip_items for defendants and judges."""
from __future__ import annotations

from miniville import courts, db as dbmod, trust_ledger


def _seed_court(conn):
    trust_ledger.ensure_trust_schema(conn)
    for i, name in enumerate(("Elena", "Frank", "Judge Mara", "Juror One", "Juror Two"), start=1):
        conn.execute(
            """INSERT INTO agents(id, name, age, alive, is_child, occupation, standing)
               VALUES (?, ?, 40, 1, 0, 'clerk', 10)""",
            (i, name),
        )
        conn.execute(
            """INSERT INTO agent_state(agent_id, money_cents, place_id, activity, mood)
               VALUES (?, 100000, NULL, 'idle', 'calm')""",
            (i,),
        )
    conn.execute("INSERT INTO town_account(id, balance_cents) VALUES (1, 50000) ON CONFLICT(id) DO NOTHING")
    # Seed a rival relationship so _find_dispute finds a civil dispute
    conn.execute(
        """INSERT INTO relationships(a_id, b_id, familiarity, affinity, romance, label, interactions, last_met_tick)
           VALUES (1, 2, 50.0, -45.0, 0.0, 'rival', 5, 10)"""
    )


def test_court_verdict_emits_gossip():
    conn = dbmod.connect(":memory:")
    _seed_court(conn)
    found = None
    for s in range(30):
        res = courts.daily_courts(conn, day=30 + s * 15, seed=f"court_gossip_{s}")
        if res.get("heard") and res.get("verdict") in ("restitution_ordered", "mediated_settlement"):
            found = res
            break

    assert found is not None
    row = conn.execute(
        "SELECT subject_id, sentiment, reach_count, trust_delta, summary "
        "FROM gossip_items ORDER BY id DESC LIMIT 1"
    ).fetchone()
    assert row is not None
    assert int(row["reach_count"]) == 2
    if found["verdict"] == "restitution_ordered":
        assert row["sentiment"] == "negative"
        assert float(row["trust_delta"]) == -2.0
    else:
        assert row["sentiment"] == "positive"
        assert float(row["trust_delta"]) == 1.5
