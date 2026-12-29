"""Tests for bilateral household peace talks and crisis deferral."""
from miniville import db as dbmod
from miniville import household_mediation, trust_ledger, utilities


def test_household_mediation_defers_during_brownout_and_heals_bilaterally(tmp_path):
    conn = dbmod.connect(tmp_path / "t.db")
    try:
        trust_ledger.ensure_trust_schema(conn)
        utilities.ensure_utilities_schema(conn)
        conn.execute("INSERT INTO households (name) VALUES ('Maple House')")
        hid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        ids = []
        for name in ("Sam", "Jordan"):
            conn.execute(
                "INSERT INTO agents (name, age, alive, is_child, household_id, standing) "
                "VALUES (?, 32, 1, 0, ?, 50)",
                (name, hid),
            )
            ids.append(conn.execute("SELECT last_insert_rowid()").fetchone()[0])

        lo, hi = sorted(ids)
        conn.execute(
            "INSERT INTO relationships (a_id, b_id, affinity, familiarity) VALUES (?, ?, 40.0, 60.0)",
            (lo, hi),
        )
        conn.execute(
            "INSERT INTO trust_scores (a_id, b_id, trust, reliability, grudge) VALUES (?, ?, 40.0, 50.0, 12.0)",
            (ids[0], ids[1]),
        )
        conn.execute(
            "INSERT INTO trust_scores (a_id, b_id, trust, reliability, grudge) VALUES (?, ?, 45.0, 50.0, 6.0)",
            (ids[1], ids[0]),
        )

        # Brownout defers talks
        conn.execute("INSERT INTO utility_days (day, grid_status) VALUES (1, 'brownout')")
        deferred = household_mediation.daily_household_mediation(conn, day=1)
        assert deferred == {"talks": 0, "reason": "crisis_tension"}

        # Normal grid allows bilateral healing
        conn.execute("INSERT INTO utility_days (day, grid_status) VALUES (2, 'normal')")
        res = household_mediation.daily_household_mediation(conn, day=2)
        assert res["talks"] == 1

        r1 = conn.execute(
            "SELECT trust, grudge FROM trust_scores WHERE a_id = ? AND b_id = ?",
            (ids[0], ids[1]),
        ).fetchone()
        r2 = conn.execute(
            "SELECT trust, grudge FROM trust_scores WHERE a_id = ? AND b_id = ?",
            (ids[1], ids[0]),
        ).fetchone()
        assert abs(float(r1["trust"]) - 42.0) < 1e-6
        assert abs(float(r1["grudge"]) - 8.0) < 1e-6
        assert abs(float(r2["trust"]) - 46.0) < 1e-6
        assert abs(float(r2["grudge"]) - 4.0) < 1e-6
    finally:
        conn.close()
