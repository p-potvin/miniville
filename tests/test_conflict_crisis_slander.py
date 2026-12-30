"""Tests for crisis-amplified slander probability during brownouts and storms."""
from miniville import conflict, utilities
from miniville import db as dbmod


def test_effective_slander_prob_rises_during_brownout_and_storm(tmp_path):
    conn = dbmod.connect(tmp_path / "t.db")
    try:
        utilities.ensure_utilities_schema(conn)
        base = conflict.effective_slander_prob(conn)
        assert abs(base - conflict.SLANDER_P_DAY) < 1e-9

        conn.execute("INSERT INTO utility_days (day, grid_status) VALUES (1, 'brownout')")
        b_only = conflict.effective_slander_prob(conn)
        assert abs(b_only - conflict.SLANDER_P_DAY * 1.25) < 1e-9

        conn.execute(
            "INSERT INTO weather_days (day, condition, temp_f, severity) VALUES (1, 'blizzard', 12, 3)"
        )
        both = conflict.effective_slander_prob(conn)
        assert abs(both - conflict.SLANDER_P_DAY * 1.50) < 1e-9
    finally:
        conn.close()
