"""Tests verifying feuding households are excluded from household_alliances."""
from miniville import db as dbmod
from miniville import household_ties, trust_ledger


def test_recompute_alliances_skips_feuding_households(tmp_path):
    conn = dbmod.connect(tmp_path / "t.db")
    try:
        trust_ledger.ensure_trust_schema(conn)
        conn.execute("INSERT INTO households (name) VALUES ('Hatfields')")
        ha = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute("INSERT INTO households (name) VALUES ('McCoys')")
        hb = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

        conn.execute(
            "INSERT INTO agents (name, age, alive, is_child, household_id, standing) VALUES ('H1', 35, 1, 0, ?, 50)",
            (ha,),
        )
        h1 = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            "INSERT INTO agents (name, age, alive, is_child, household_id, standing) VALUES ('M1', 35, 1, 0, ?, 50)",
            (hb,),
        )
        m1 = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

        lo, hi = sorted((h1, m1))
        conn.execute(
            "INSERT INTO relationships (a_id, b_id, affinity, familiarity, label) VALUES (?, ?, 55.0, 50.0, 'friend')",
            (lo, hi),
        )
        conn.execute(
            "INSERT INTO trust_scores (a_id, b_id, trust, reliability, grudge) VALUES (?, ?, 30.0, 50.0, 20.0)",
            (h1, m1),
        )

        res = household_ties.recompute_alliances(conn, day=7, force=True)
        assert res["alliances"] == 0
    finally:
        conn.close()
