"""Tests for v4.58: completed civic_projects emit positive gossip for sponsor."""
from __future__ import annotations

from miniville import civic_projects, db as dbmod


def test_civic_project_completion_emits_positive_gossip():
    conn = dbmod.connect(":memory:")
    conn.execute(
        "INSERT INTO places(id, name, kind, district, capacity) VALUES (1, 'Town Green', 'park', 'Downtown', 20)"
    )
    conn.execute(
        """INSERT INTO agents(id, name, age, alive, is_child, occupation, standing, home_place_id)
           VALUES (1, 'Elena', 39, 1, 0, 'architect', 15, 1)"""
    )
    conn.execute(
        """INSERT INTO agent_state(agent_id, money_cents, place_id, activity, mood)
           VALUES (1, 100000, 1, 'idle', 'calm')"""
    )
    conn.execute(
        """INSERT INTO civic_projects(
               key, title, district, venue_id, sponsor_id,
               target_cents, funded_cents, volunteer_hours, target_hours,
               status, started_tick, benefit
           ) VALUES ('gazebo', 'Bandstand Gazebo', 'Downtown', 1, 1,
                     10000, 10000, 20, 20, 'active', 0, '+15 park capacity')"""
    )

    res = civic_projects.step_active_project(conn, tick=10 * 48, seed="cp_gossip")
    assert res["completed"] == 1

    grow = conn.execute(
        "SELECT subject_id, sentiment, reach_count, trust_delta, summary "
        "FROM gossip_items ORDER BY id DESC LIMIT 1"
    ).fetchone()
    assert grow is not None
    assert int(grow["subject_id"]) == 1
    assert grow["sentiment"] == "positive"
    assert int(grow["reach_count"]) == 2
    assert float(grow["trust_delta"]) == 2.0
    assert "Elena finished the Bandstand Gazebo" in grow["summary"]
