"""Tests for crisis-doubled conserved alliance gifts in household_gifts."""
from miniville import db as dbmod
from miniville import household_gifts, trust_ledger, utilities


def test_alliance_gifts_double_during_brownout_and_conserve_money(tmp_path):
    conn = dbmod.connect(tmp_path / "t.db")
    try:
        trust_ledger.ensure_trust_schema(conn)
        utilities.ensure_utilities_schema(conn)
        conn.execute(
            """CREATE TABLE IF NOT EXISTS household_alliances (
                 day INTEGER, hh_a_id INTEGER, hh_b_id INTEGER,
                 bridge_links INTEGER, avg_affinity REAL
               )"""
        )
        conn.execute("INSERT INTO households (name) VALUES ('House A')")
        ha = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute("INSERT INTO households (name) VALUES ('House B')")
        hb = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

        conn.execute(
            "INSERT INTO agents (name, age, alive, is_child, household_id, standing) VALUES ('Giver', 35, 1, 0, ?, 60)",
            (ha,),
        )
        gid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            "INSERT INTO agents (name, age, alive, is_child, household_id, standing) VALUES ('Receiver', 30, 1, 0, ?, 50)",
            (hb,),
        )
        rid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

        conn.execute("INSERT INTO agent_state (agent_id, money_cents) VALUES (?, 20000)", (gid,))
        conn.execute("INSERT INTO agent_state (agent_id, money_cents) VALUES (?, 1000)", (rid,))
        lo, hi = sorted((gid, rid))
        conn.execute(
            "INSERT INTO relationships (a_id, b_id, affinity, familiarity) VALUES (?, ?, 50.0, 50.0)",
            (lo, hi),
        )
        conn.execute("INSERT INTO household_alliances (day, hh_a_id, hh_b_id, bridge_links, avg_affinity) VALUES (1, ?, ?, 2, 50.0)", (ha, hb))
        conn.execute("INSERT INTO utility_days (day, grid_status) VALUES (2, 'brownout')")

        before = conn.execute("SELECT SUM(money_cents) AS s FROM agent_state").fetchone()["s"]
        res = household_gifts.maybe_exchange_alliance_gifts(conn, day=2, force=True)
        after = conn.execute("SELECT SUM(money_cents) AS s FROM agent_state").fetchone()["s"]

        assert res["gifts"] == 1
        assert res["total_cents"] == 1000
        assert before == after
        row = conn.execute("SELECT summary, amount_cents FROM household_gifts").fetchone()
        assert row["amount_cents"] == 1000
        assert "crisis alliance gift" in row["summary"]
    finally:
        conn.close()
