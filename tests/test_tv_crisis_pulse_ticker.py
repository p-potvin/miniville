"""Tests for breaking CRISIS PULSE alert on the TV broadcast ticker."""
from miniville import db as dbmod
from miniville import tv, utilities


def test_tv_ticker_shows_crisis_pulse_on_brownout_or_severe_weather(tmp_path):
    conn = dbmod.connect(tmp_path / "t.db")
    try:
        utilities.ensure_utilities_schema(conn)
        conn.execute(
            "INSERT INTO utility_days (day, grid_status) VALUES (4, 'brownout')"
        )
        conn.execute(
            "INSERT INTO weather_days (day, condition, temp_f, severity) VALUES (4, 'blizzard', 14, 3)"
        )
        items = tv._broadcast_ticker(conn, tick=4 * 48)
        crisis = [it for it in items if it.get("kind") == "crisis_pulse"]
        assert len(crisis) == 1
        assert crisis[0]["badge"] == "🔴 CRISIS PULSE"
        assert "brownout" in crisis[0]["text"].lower()
        assert "blizzard" in crisis[0]["text"].lower()
    finally:
        conn.close()
