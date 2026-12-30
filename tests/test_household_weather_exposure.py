"""Tests for weather severity and brownout exposure in household_wellbeing_snapshot."""
from miniville import db as dbmod
from miniville import household_solidarity, utilities


def test_household_wellbeing_surfaces_weather_and_brownout_crisis(tmp_path):
    conn = dbmod.connect(tmp_path / "t.db")
    try:
        utilities.ensure_utilities_schema(conn)
        conn.execute("INSERT INTO households (name) VALUES ('Oak St Home')")
        hid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        for i in range(2):
            conn.execute(
                "INSERT INTO agents (name, age, alive, is_child, household_id, standing) VALUES (?, 30, 1, 0, ?, 50)",
                (f"Member {i}", hid),
            )

        calm = household_solidarity.household_wellbeing_snapshot(conn)
        assert calm["weather_severity"] == 0
        assert calm["crisis_alert"] is False
        assert calm["exposed_households"] == 0

        conn.execute(
            "INSERT INTO weather_days (day, condition, temp_f, severity) VALUES (3, 'blizzard', 12, 3)"
        )
        storm = household_solidarity.household_wellbeing_snapshot(conn)
        assert storm["weather_severity"] == 3
        assert storm["crisis_alert"] is True
        assert storm["exposed_households"] == 1
    finally:
        conn.close()
