"""Integration checks for trust_ledger hooks & money conservation (v1.78)."""
from __future__ import annotations

from miniville import correspondence, courts, db as dbmod, potlucks
from miniville.timekeeper import TICKS_PER_DAY


def _total_money(conn) -> int:
    a = conn.execute("SELECT COALESCE(SUM(money_cents), 0) AS s FROM agent_state").fetchone()["s"]
    b = conn.execute("SELECT COALESCE(SUM(balance_cents), 0) AS s FROM businesses").fetchone()["s"]
    t = conn.execute("SELECT COALESCE(balance_cents, 0) AS s FROM town_account WHERE id = 1").fetchone()
    return int(a) + int(b) + (int(t["s"]) if t else 0)


def test_social_trust_hooks_conserve_money(tmp_path):
    p = tmp_path / "int.db"
    c = dbmod.connect(p)
    for idx, nm in enumerate(("Alice", "Bob", "Judge", "J1", "J2", "J3")):
        c.execute(
            "INSERT INTO agents (name, age, sex, alive, is_child, origin_state) VALUES (?, ?, 'F', 1, 0, 'QC')",
            (nm, 28 + idx),
        )
        aid = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        c.execute("INSERT INTO agent_state (agent_id, money_cents, social, fun, stress) VALUES (?, 8000, 50, 50, 20)", (aid,))
    c.execute("UPDATE town_account SET balance_cents = 10000 WHERE id = 1")
    c.execute("INSERT INTO relationships (a_id, b_id, familiarity, affinity, label) VALUES (1, 2, 50, -35, 'rival')")
    c.commit()

    before = _total_money(c)
    potlucks._warm_pair(c, 1, 2, tick=5 * TICKS_PER_DAY)
    correspondence.bond_over_origins(c, 6 * TICKS_PER_DAY, seed="cons")
    for day in range(1, 30):
        if courts.daily_courts(c, day=day, seed="cons"):
            break
    c.commit()

    assert _total_money(c) == before
    assert c.execute("SELECT COUNT(*) AS n FROM trust_scores").fetchone()["n"] >= 2
    c.close()
