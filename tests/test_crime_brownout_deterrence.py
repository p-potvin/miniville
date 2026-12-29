"""Tests for brownout darkness lowering police catch chance."""
from miniville import crime
from miniville import db as dbmod
from miniville import utilities


def test_brownout_drops_catch_chance(tmp_path):
    conn = dbmod.connect(tmp_path / "t.db")
    try:
        utilities.ensure_utilities_schema(conn)
        conn.execute(
            "INSERT INTO places (name, kind, district, capacity, tags) VALUES ('Town Hall', 'civic', 'Center', 50, '[]')"
        )
        hall_id = conn.execute("SELECT id FROM places WHERE name='Town Hall'").fetchone()["id"]
        # Seed 2 Town Hall jobs -> base 0.20 + 2 * 0.04 = 0.28
        for i in range(2):
            conn.execute(
                "INSERT INTO agents (name, age, alive, is_child, standing) VALUES (?, 30, 1, 0, 50)",
                (f"Officer {i}",),
            )
            aid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
            conn.execute(
                "INSERT INTO jobs (agent_id, place_id, role, wage_cents, shift_start, shift_end, work_days, started_tick) VALUES (?, ?, 'officer', 5000, 8, 16, '0,1,2,3,4', 0)",
                (aid, hall_id),
            )

        normal = crime.catch_chance(conn)
        assert abs(normal - 0.28) < 1e-9

        conn.execute(
            "INSERT INTO utility_days (day, grid_status) VALUES (1, 'brownout')"
        )
        dark = crime.catch_chance(conn)
        assert abs(dark - 0.18) < 1e-9

        # Normal grid restores catch chance
        conn.execute(
            "INSERT INTO utility_days (day, grid_status) VALUES (2, 'normal')"
        )
        restored = crime.catch_chance(conn)
        assert abs(restored - 0.28) < 1e-9
    finally:
        conn.close()


def test_brownout_catch_chance_floors_at_008(tmp_path):
    conn = dbmod.connect(tmp_path / "t.db")
    try:
        utilities.ensure_utilities_schema(conn)
        conn.execute(
            "INSERT INTO utility_days (day, grid_status) VALUES (1, 'brownout')"
        )
        # No Town Hall staff -> 0.20 - 0.10 = 0.10 (above floor)
        assert abs(crime.catch_chance(conn) - 0.10) < 1e-9
    finally:
        conn.close()
