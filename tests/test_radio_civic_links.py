"""Cross-module tests for WMNV radio civic bulletin, host civic_reputation & API (v3.27-v3.30)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import civic_reputation, civic_resilience, db as dbmod, outside_world, radio
from miniville.ui.server import create_app


def test_radio_host_earns_civic_reputation_and_bulletin_api(tmp_path):
    p = tmp_path / "radio_civic.db"
    conn = dbmod.connect(p)
    conn.execute(
        "INSERT INTO agents(id, name, age, sex, alive, is_child, standing) VALUES (1, 'DJ Mia', 32, 'F', 1, 0, 7)"
    )
    conn.execute("INSERT OR REPLACE INTO agent_state(agent_id, money_cents) VALUES (1, 70000)")
    conn.execute(
        "INSERT INTO radio_broadcasts(day, tick, host_id, guest_id, show_kind, title, transcript) "
        "VALUES (10, 480, 1, NULL, 'oral_history', 'Voices of Miniville', 'Welcome neighbors!')"
    )
    outside_world.ensure_outside_world_schema(conn)
    civic_resilience.ensure_resilience_schema(conn)
    conn.execute(
        "INSERT INTO outside_world_log(day, season, weather_condition, weather_severity, "
        "freight_status, supply_index, price_multiplier, visitors, migration_pressure, summary) "
        "VALUES (10, 'autumn', 'breezy', 0, 'arrived', 1.08, 0.95, 22, 0.15, 'harvest convoy arrived')"
    )
    conn.execute(
        "INSERT INTO civic_modernization(upgrade_key, label, completed_day, cost_cents, stewards_paid, effect_summary) "
        "VALUES ('fiber_mesh_backbone', 'Fiber & Mesh Backbone', 10, 75000, 1, 'improves coordination')"
    )
    conn.commit()

    rep = civic_reputation.civic_record(conn, 1, day=10)
    assert rep["broadcasts_hosted"] == 1
    assert rep["civic_bonus"] >= 0.15

    bulletin = radio.build_radio_civic_bulletin(conn)
    assert bulletin["station"] == "WMNV 94.3 FM"
    assert bulletin["count"] >= 2
    conn.close()

    client = TestClient(create_app(p))
    resp = client.get("/api/radio/bulletin")
    assert resp.status_code == 200
    data = resp.json()
    assert data["station"] == "WMNV 94.3 FM"
    assert any("Fiber & Mesh Backbone" in line for line in data["bulletins"])
