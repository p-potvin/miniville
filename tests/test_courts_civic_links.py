"""Cross-module tests for courts <-> trust_ledger <-> civic_reputation <-> newspaper (v3.23-v3.26)."""
from __future__ import annotations

from miniville import civic_reputation, courts, db as dbmod, newspaper


def _total_money(conn) -> int:
    wallets = conn.execute("SELECT COALESCE(SUM(money_cents), 0) AS s FROM agent_state").fetchone()["s"]
    purse = conn.execute("SELECT COALESCE(balance_cents, 0) AS s FROM town_account WHERE id = 1").fetchone()["s"]
    return int(wallets) + int(purse)


def _seed_court_town(conn):
    for aid, name, cash, standing in (
        (1, "JudgeAda", 200000, 20),
        (2, "PlaintiffBen", 80000, 5),
        (3, "DefendantCara", 80000, 4),
        (4, "JurorDan", 60000, 5),
        (5, "JurorEli", 60000, 5),
        (6, "JurorFay", 60000, 5),
    ):
        conn.execute(
            "INSERT INTO agents(id, name, age, sex, alive, is_child, standing) VALUES (?, ?, 40, 'F', 1, 0, ?)",
            (aid, name, standing),
        )
        conn.execute(
            "INSERT OR REPLACE INTO agent_state(agent_id, money_cents, stress) VALUES (?, ?, 30.0)",
            (aid, cash),
        )
    conn.execute("INSERT OR REPLACE INTO town_account(id, balance_cents) VALUES (1, 200000)")
    conn.execute(
        "INSERT INTO relationships(a_id, b_id, familiarity, affinity, romance, label) "
        "VALUES (2, 3, 20, -40.0, 0, 'rival')"
    )


def test_court_hearing_credits_judge_and_conserves_money(tmp_path):
    p = tmp_path / "ct_civic.db"
    conn = dbmod.connect(p)
    _seed_court_town(conn)
    before = _total_money(conn)

    # Run deterministic day until a case is heard
    heard = None
    for d in range(12, 60):
        res = courts.daily_courts(conn, day=d, seed="court-civic-seed")
        if res and res.get("verdict") in ("mediated_settlement", "restitution_ordered"):
            heard = res
            break

    assert heard is not None
    assert _total_money(conn) == before

    jid = int(heard["judge_id"])
    rep = civic_reputation.civic_record(conn, jid, day=int(heard["day"]))
    assert rep["cases_presided"] >= 1
    assert rep["civic_bonus"] >= 0.20

    # At least one party gained trust toward the presiding judge
    rows = conn.execute(
        "SELECT trust FROM trust_scores WHERE b_id = ? AND trust > 50.0",
        (jid,),
    ).fetchall()
    assert len(rows) >= 1
    assert all(float(r["trust"]) > 50.0 for r in rows)
    conn.close()


def test_newspaper_routes_court_loan_and_relief_tags():
    for tag in ("court_case", "loan_issued", "relief_drive"):
        assert tag in newspaper.SECTIONS
