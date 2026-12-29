"""Tests for Crisis Desk headline and crisis_pulse field in gazette_brief."""
from miniville import db as dbmod
from miniville import gazette_brief, utilities


def test_gazette_brief_includes_crisis_pulse_and_headline(tmp_path):
    conn = dbmod.connect(tmp_path / "t.db")
    try:
        utilities.ensure_utilities_schema(conn)
        conn.execute("INSERT INTO utility_days (day, grid_status) VALUES (2, 'brownout')")
        conn.execute(
            "INSERT INTO weather_days (day, condition, temp_f, severity) VALUES (2, 'storm', 30, 2)"
        )
        brief = gazette_brief.build_civic_brief(conn, limit=3)
        assert brief["crisis_pulse"]["active"] is True
        assert brief["crisis_pulse"]["grid_status"] == "brownout"
        assert brief["crisis_pulse"]["weather_severity"] == 2
        assert brief["headlines"][0].startswith("Crisis Desk:")
    finally:
        conn.close()
