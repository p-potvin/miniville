"""Tests for GET /api/town/crisis-pulse aggregation endpoint."""
from fastapi.testclient import TestClient

from miniville import db as dbmod
from miniville import hardship_events, utilities
from miniville.ui.server import create_app


def test_crisis_pulse_endpoint(tmp_path):
    db_path = tmp_path / "t.db"
    conn = dbmod.connect(db_path)
    try:
        utilities.ensure_utilities_schema(conn)
        hardship_events.ensure_hardship_schema(conn)
        conn.execute(
            "INSERT INTO utility_days (day, grid_status) VALUES (5, 'brownout')"
        )
        conn.execute(
            """INSERT INTO hardship_events (day, kind, a_id, b_id, amount_cents, summary)
               VALUES (5, 'price_squeeze', NULL, NULL, 0, 'Prices spiked')"""
        )
        conn.commit()
    finally:
        conn.close()

    client = TestClient(create_app(db_path))
    resp = client.get("/api/town/crisis-pulse")
    assert resp.status_code == 200
    data = resp.json()
    assert data["grid_status"] == "brownout"
    assert data["hardship_events_7d"] == 1
    assert "crime_offend_prob" in data
    assert "crime_catch_chance" in data
    assert data["crime_catch_chance"] <= 0.15
    assert "crime_elevated" in data
    assert "boycotts_active" in data
