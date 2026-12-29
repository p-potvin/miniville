"""Tests for conserved emergency town hardship stipends in relief.py."""
from miniville import db as dbmod
from miniville import relief


def _total_money(conn):
    town = conn.execute("SELECT balance_cents FROM town_account WHERE id = 1").fetchone()["balance_cents"]
    agents = conn.execute("SELECT COALESCE(SUM(money_cents), 0) AS s FROM agent_state").fetchone()["s"]
    return int(town) + int(agents)


def test_emergency_stipend_conserves_money_and_respects_balance(tmp_path):
    conn = dbmod.connect(tmp_path / "t.db")
    try:
        conn.execute("UPDATE town_account SET balance_cents = 5000 WHERE id = 1")
        ids = []
        for name, cents in [("Poor One", 100), ("Poor Two", 200), ("Rich One", 50000)]:
            conn.execute(
                "INSERT INTO agents (name, age, alive, is_child, standing) VALUES (?, 30, 1, 0, 50)",
                (name,),
            )
            aid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
            conn.execute(
                "INSERT INTO agent_state (agent_id, money_cents, stress) VALUES (?, ?, 40.0)",
                (aid, cents),
            )
            ids.append(aid)

        before = _total_money(conn)
        res = relief.issue_emergency_stipend(conn, day=10)
        after = _total_money(conn)

        assert res["paid_count"] == 2
        assert res["total_cents"] == 4000
        assert res["recipients"] == [ids[0], ids[1]]
        assert after == before
        assert conn.execute("SELECT balance_cents FROM town_account WHERE id = 1").fetchone()["balance_cents"] == 1000
        assert conn.execute("SELECT money_cents FROM agent_state WHERE agent_id = ?", (ids[0],)).fetchone()["money_cents"] == 2100
        assert conn.execute("SELECT money_cents FROM agent_state WHERE agent_id = ?", (ids[1],)).fetchone()["money_cents"] == 2200

        # Insufficient town_account balance (< 2000) skips payout cleanly
        res2 = relief.issue_emergency_stipend(conn, day=11)
        assert res2["paid_count"] == 0
        assert res2["total_cents"] == 0
        assert _total_money(conn) == before
    finally:
        conn.close()
