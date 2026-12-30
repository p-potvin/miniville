"""Tests for v4.43: fire_brigade rebuild emits positive gossip and teammate trust."""
from __future__ import annotations

from miniville import db as dbmod, fire_brigade, trust_ledger


def test_brigade_rebuild_emits_gossip_and_trust():
    conn = dbmod.connect(":memory:")
    trust_ledger.ensure_trust_schema(conn)
    conn.execute(
        "INSERT INTO places(id, name, kind, district) VALUES (10, 'Home A', 'home', 'Downtown'), (20, 'Bakery', 'shop', 'Downtown')"
    )
    conn.execute(
        """INSERT INTO businesses(place_id, owner_id, balance_cents, status, reopen_day)
           VALUES (20, 1, 10000, 'closed', 10)"""
    )
    for i, name in enumerate(("Captain Lee", "Sam", "Nora"), start=1):
        conn.execute(
            """INSERT INTO agents(id, name, age, alive, is_child, occupation, standing, home_place_id)
               VALUES (?, ?, 35, 1, 0, 'worker', 8, 10)""",
            (i, name),
        )
        conn.execute(
            """INSERT INTO agent_state(agent_id, money_cents, place_id, activity, mood, vitality, social, stress)
               VALUES (?, 50000, 10, 'idle', 'calm', 80, 50, 20)""",
            (i,),
        )
        conn.execute(
            """INSERT INTO fire_brigade(agent_id, district, role, drills_completed, rescues_count, joined_tick)
               VALUES (?, 'Downtown', ?, 0, 0, 0)""",
            (i, "captain" if i == 1 else "volunteer"),
        )

    # day 2 satisfies day % 4 == 2; reopen_day=10 > day+1=3
    res = fire_brigade.run_brigade_drills(conn, tick=2 * 48, seed="fb_test")
    assert res["rebuilds"] == 1

    grow = conn.execute(
        "SELECT sentiment, reach_count, trust_delta, summary FROM gossip_items ORDER BY id DESC LIMIT 1"
    ).fetchone()
    assert grow is not None
    assert grow["sentiment"] == "positive"
    assert int(grow["reach_count"]) == 2
    assert float(grow["trust_delta"]) == 2.5
    assert "rebuild crew at Bakery" in grow["summary"]

    tcnt = conn.execute(
        "SELECT COUNT(*) AS n FROM trust_scores WHERE reason = 'brigade_rebuild'"
    ).fetchone()["n"]
    assert tcnt >= 1
