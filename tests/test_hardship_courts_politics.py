"""Cross-system tests for hardship feud flare-ups -> courts & hardship strain -> politics (v3.59-v3.62)."""
from __future__ import annotations

from miniville import courts, db as dbmod, economy, hardship_events, politics


def _seed_residents(conn):
    for aid, name, cents in (
        (1, "PlaintAda", 50000),
        (2, "DefendBo", 40000),
        (3, "JudgeCy", 90000),
        (4, "JurorDi", 55000),
        (5, "JurorEd", 58000),
    ):
        conn.execute(
            "INSERT INTO agents(id, name, age, sex, alive, is_child, standing) "
            "VALUES (?, ?, 38, 'F', 1, 0, 10)",
            (aid, name),
        )
        conn.execute(
            "INSERT OR REPLACE INTO agent_state(agent_id, money_cents) VALUES (?, ?)",
            (aid, cents),
        )


def test_hardship_feud_flareup_enters_court_and_conserves_money(tmp_path):
    p = tmp_path / "hardship_court.db"
    conn = dbmod.connect(p)
    _seed_residents(conn)
    hardship_events.ensure_hardship_schema(conn)
    courts.ensure_courts_schema(conn)

    conn.execute(
        "INSERT INTO hardship_events(day, kind, a_id, b_id, amount_cents, trigger, summary) "
        "VALUES (15, 'feud_flareup', 1, 2, 0, 'brownout', 'shouted in the dark')"
    )
    conn.commit()

    dispute = courts._find_dispute(conn, day=16)
    assert dispute == ("hardship_feud_hearing", 1, 2)

    before = (
        conn.execute("SELECT SUM(money_cents) AS s FROM agent_state").fetchone()["s"]
        + economy.town_balance(conn)
    )
    res = {"heard": False}
    for d in range(16, 28):
        res = courts.daily_courts(conn, day=d, seed="hc-court")
        if res.get("heard"):
            break
    after = (
        conn.execute("SELECT SUM(money_cents) AS s FROM agent_state").fetchone()["s"]
        + economy.town_balance(conn)
    )
    assert after == before
    assert res.get("heard") is True
    row = conn.execute("SELECT kind FROM court_cases ORDER BY id DESC LIMIT 1").fetchone()
    assert row is not None and row["kind"] == "hardship_feud_hearing"
    conn.close()


def test_politics_votes_yes_respects_hardship_bias():
    member = {"backers_wallet": 100000, "backers_unemployed": 0.0}
    # Rich district normally rejects raising min_wage (lean = -1)
    assert politics._votes_yes("min_wage", 1, member, median_wallet=50000, town_unemployment=0.1, support=0.0, hardship_bias=0.0) is False
    # Combined with moderate press support, hardship_bias flips the seat
    assert politics._votes_yes("min_wage", 1, member, median_wallet=50000, town_unemployment=0.1, support=0.45, hardship_bias=0.45) is True
