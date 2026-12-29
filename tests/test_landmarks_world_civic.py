"""Cross-module tests for civic_projects landmarks <-> outside_world <-> civic_reputation <-> gazette_brief (v3.31-v3.34)."""
from __future__ import annotations

from miniville import civic_reputation, db as dbmod, gazette_brief, newspaper, outside_world


def _seed(conn):
    conn.execute(
        "INSERT INTO agents(id, name, age, sex, alive, is_child, standing) VALUES (1, 'SponsorAda', 44, 'F', 1, 0, 12)"
    )
    conn.execute("INSERT OR REPLACE INTO agent_state(agent_id, money_cents) VALUES (1, 150000)")
    conn.execute("INSERT INTO weather_days(day, condition, temp_f, severity) VALUES (15, 'clear', 72, 0)")


def test_completed_landmarks_boost_visitors_migration_and_civic_rep(tmp_path):
    p_base = tmp_path / "lm_base.db"
    c_base = dbmod.connect(p_base)
    _seed(c_base)
    base_ow = outside_world.daily_outside_pulse(c_base, day=15, tick=15 * 48, seed="lm-seed")
    c_base.close()

    p_lm = tmp_path / "lm_full.db"
    c_lm = dbmod.connect(p_lm)
    _seed(c_lm)
    for key, title in (
        ("lakeshore_bandstand", "Lakeshore Acoustic Bandstand"),
        ("flats_tool_library", "The Flats Cooperative Tool Library"),
    ):
        c_lm.execute(
            "INSERT INTO civic_projects(key, title, district, sponsor_id, status, benefit) "
            "VALUES (?, ?, 'Lakeshore', 1, 'completed', 'boost')",
            (key, title),
        )
    lm_ow = outside_world.daily_outside_pulse(c_lm, day=15, tick=15 * 48, seed="lm-seed")
    assert lm_ow["visitors"] > base_ow["visitors"]
    assert lm_ow["migration_pressure"] > base_ow["migration_pressure"]

    rep = civic_reputation.civic_record(c_lm, 1, day=15)
    assert rep["projects_sponsored"] == 2
    assert rep["civic_bonus"] >= 0.70

    brief = gazette_brief.build_civic_brief(c_lm, limit=5)
    assert brief["landmarks_completed"] == 2
    c_lm.close()


def test_newspaper_routes_landmark_tags():
    assert "civic_project" in newspaper.SECTIONS
    assert "landmark" in newspaper.SECTIONS
