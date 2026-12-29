"""Tests for Crisis Advisory bulletin on WMNV 94.3 FM radio."""
from miniville import db as dbmod
from miniville import radio, utilities


def test_radio_bulletin_airs_crisis_advisory_on_brownout_or_storm(tmp_path):
    conn = dbmod.connect(tmp_path / "t.db")
    try:
        utilities.ensure_utilities_schema(conn)
        conn.execute("INSERT INTO utility_days (day, grid_status) VALUES (3, 'brownout')")
        conn.execute(
            "INSERT INTO weather_days (day, condition, temp_f, severity) VALUES (3, 'blizzard', 10, 3)"
        )
        res = radio.build_radio_civic_bulletin(conn)
        advisories = [b for b in res["bulletins"] if b.startswith("Crisis Advisory:")]
        assert len(advisories) == 1
        assert "brownout" in advisories[0].lower()
        assert "blizzard" in advisories[0].lower()
    finally:
        conn.close()
