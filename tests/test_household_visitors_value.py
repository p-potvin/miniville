"""Tests for gift_cents_exchanged in household_visitors.list_active_alliances."""
from miniville import db as dbmod
from miniville import household_gifts, household_visitors


def test_list_active_alliances_sums_gift_cents(tmp_path):
    conn = dbmod.connect(tmp_path / "t.db")
    try:
        household_gifts.ensure_household_gifts_schema(conn)
        conn.execute("INSERT INTO households (name) VALUES ('A')")
        ha = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute("INSERT INTO households (name) VALUES ('B')")
        hb = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            "INSERT INTO agents (name, age, alive, is_child, household_id, standing) VALUES ('Giver', 30, 1, 0, ?, 50)",
            (ha,),
        )
        ga = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            "INSERT INTO agents (name, age, alive, is_child, household_id, standing) VALUES ('Recv', 30, 1, 0, ?, 50)",
            (hb,),
        )
        rb = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

        conn.execute(
            "INSERT INTO household_alliances (day, hh_a_id, hh_b_id, bridge_links, avg_affinity) "
            "VALUES (5, ?, ?, 2, 55.0)",
            (ha, hb),
        )
        conn.execute(
            "INSERT INTO household_gifts (day, giver_id, receiver_id, amount_cents, summary) "
            "VALUES (5, ?, ?, 1000, 'Crisis gift')",
            (ga, rb),
        )

        rows = household_visitors.list_active_alliances(conn, limit=5)
        assert len(rows) == 1
        assert rows[0]["gifts_exchanged"] == 1
        assert rows[0]["gift_cents_exchanged"] == 1000
    finally:
        conn.close()
