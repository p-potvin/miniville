"""Tests for v4.44: relief drives emit positive gossip_items for the organizer."""
from __future__ import annotations

from miniville import db as dbmod, relief, trust_ledger


def test_relief_drive_emits_positive_gossip():
    conn = dbmod.connect(":memory:")
    trust_ledger.ensure_trust_schema(conn)
    relief.ensure_relief_schema(conn)
    conn.execute(
        "INSERT INTO places(id, name, kind, district) VALUES (10, 'Home A', 'home', 'Downtown')"
    )
    # Seed wealthy donors and low-cash recipients in Downtown
    for i in range(1, 5):
        conn.execute(
            """INSERT INTO agents(id, name, age, alive, is_child, occupation, standing, home_place_id)
               VALUES (?, ?, 36, 1, 0, 'merchant', 12, 10)""",
            (i, f"Donor{i}"),
        )
        conn.execute(
            """INSERT INTO agent_state(agent_id, money_cents, place_id, activity, mood, stress)
               VALUES (?, 500000, 10, 'idle', 'calm', 15)""",
            (i,),
        )
    for i in range(5, 8):
        conn.execute(
            """INSERT INTO agents(id, name, age, alive, is_child, occupation, standing, home_place_id)
               VALUES (?, ?, 30, 1, 0, 'laborer', 4, 10)""",
            (i, f"Need{i}"),
        )
        conn.execute(
            """INSERT INTO agent_state(agent_id, money_cents, place_id, activity, mood, stress)
               VALUES (?, 500, 10, 'idle', 'worried', 70)""",
            (i,),
        )
    # Trigger brownout so relief drive runs immediately
    conn.execute(
        "INSERT INTO utility_days(day, grid_status, outage_district) VALUES (20, 'brownout', 'Downtown')"
    )

    before_total = (
        conn.execute("SELECT SUM(money_cents) AS s FROM agent_state").fetchone()["s"]
        + conn.execute("SELECT balance_cents AS b FROM town_account").fetchone()["b"]
    )
    res = relief.daily_relief(conn, day=20, seed="rel_test")
    after_total = (
        conn.execute("SELECT SUM(money_cents) AS s FROM agent_state").fetchone()["s"]
        + conn.execute("SELECT balance_cents AS b FROM town_account").fetchone()["b"]
    )
    assert before_total == after_total
    assert res.get("raised_cents", 0) > 0

    grow = conn.execute(
        "SELECT subject_id, sentiment, reach_count, trust_delta, summary "
        "FROM gossip_items ORDER BY id DESC LIMIT 1"
    ).fetchone()
    assert grow is not None
    assert grow["sentiment"] == "positive"
    assert int(grow["reach_count"]) == 2
    assert float(grow["trust_delta"]) == 2.0
    assert "rallied" in grow["summary"]
