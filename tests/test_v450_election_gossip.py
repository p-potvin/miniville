"""Tests for v4.50: election rivalries emit negative gossip_items."""
from __future__ import annotations

from miniville import db as dbmod, politics, trust_ledger


def test_election_rivalry_emits_gossip():
    conn = dbmod.connect(":memory:")
    trust_ledger.ensure_trust_schema(conn)
    conn.execute(
        "INSERT INTO places(id, name, kind, district) VALUES (1, 'Home1', 'home', 'Downtown'), (2, 'Home2', 'home', 'Uptown')"
    )
    for i in range(1, 15):
        dist = "Downtown" if i <= 7 else "Uptown"
        pid = 1 if i <= 7 else 2
        conn.execute(
            """INSERT INTO agents(id, name, age, alive, is_child, occupation, standing, home_place_id)
               VALUES (?, ?, 35, 1, 0, 'clerk', ?, ?)""",
            (i, f"Voter{i}", 20 - (i % 5), pid),
        )
        conn.execute(
            """INSERT INTO agent_state(agent_id, money_cents, place_id, activity, mood)
               VALUES (?, 50000, ?, 'idle', 'calm')""",
            (i, pid),
        )

    politics.hold_election(conn, tick=30 * 48, seed="elec_gossip")
    grow = conn.execute(
        "SELECT sentiment, reach_count, trust_delta, summary "
        "FROM gossip_items WHERE summary LIKE 'Bitter race%' ORDER BY id DESC LIMIT 1"
    ).fetchone()
    assert grow is not None
    assert grow["sentiment"] == "negative"
    assert int(grow["reach_count"]) == 2
    assert float(grow["trust_delta"]) == -1.5
