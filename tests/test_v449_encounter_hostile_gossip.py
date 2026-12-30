"""Tests for v4.49: hostile encounters emit negative gossip_items."""
from __future__ import annotations

from miniville import db as dbmod, encounters, trust_ledger


def test_hostile_encounter_emits_negative_gossip():
    conn = dbmod.connect(":memory:")
    trust_ledger.ensure_trust_schema(conn)
    for i, name in enumerate(("Iris", "Jude"), start=1):
        conn.execute(
            """INSERT INTO agents(
                   id, name, age, alive, is_child, occupation, standing
               ) VALUES (?, ?, 31, 1, 0, 'clerk', 5)""",
            (i, name),
        )
        conn.execute(
            """INSERT INTO agent_state(agent_id, money_cents, place_id, activity, mood, social, stress)
               VALUES (?, 50000, NULL, 'idle', 'angry', 50, 80)""",
            (i,),
        )
    # Seed hostile/rival starting relationship to steer toward hostile tone
    conn.execute(
        """INSERT INTO relationships(a_id, b_id, familiarity, affinity, romance, label, interactions, last_met_tick)
           VALUES (1, 2, 40.0, -70.0, 0.0, 'rival', 4, 0)"""
    )

    a = dict(conn.execute("SELECT * FROM agents WHERE id=1").fetchone())
    b = dict(conn.execute("SELECT * FROM agents WHERE id=2").fetchone())
    hit = False
    for k in range(40):
        encounters.interact(conn, a, b, place_id=None, tick=10 * 48 + k, seed=f"hostile_{k}")
        if conn.execute("SELECT 1 FROM gossip_items WHERE sentiment = 'negative' LIMIT 1").fetchone():
            hit = True
            break

    assert hit is True
    grow = conn.execute(
        "SELECT source_id, subject_id, sentiment, reach_count, trust_delta, summary "
        "FROM gossip_items ORDER BY id DESC LIMIT 1"
    ).fetchone()
    assert grow is not None
    assert grow["sentiment"] == "negative"
    assert int(grow["reach_count"]) == 1
    assert float(grow["trust_delta"]) == -1.5
    assert "heated exchange" in grow["summary"]
