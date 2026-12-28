"""Cross-module integration tests for civic_guarantees (v2.87-v2.90)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import (
    civic_guarantees,
    cli,
    db as dbmod,
    trust_ledger,
)
from miniville.ui.server import create_app


def _total_money(conn) -> int:
    wallets = conn.execute(
        "SELECT COALESCE(SUM(money_cents), 0) AS s FROM agent_state"
    ).fetchone()["s"]
    purse = conn.execute(
        "SELECT COALESCE(balance_cents, 0) AS s FROM town_account WHERE id = 1"
    ).fetchone()["s"]
    return int(wallets) + int(purse)


def _seed_residents(conn):
    for name, cash, standing in (
        ("Alice", 200_000, 5),   # id=1 (guarantor / mediator)
        ("Bob", 20_000, 2),      # id=2 (borrower / feud side A)
        ("Cara", 150_000, 6),    # id=3 (lender / feud side B)
        ("Dan", 50_000, 1),      # id=4 (fragile tie target)
    ):
        cur = conn.execute(
            "INSERT INTO agents(name, age, sex, alive, is_child, standing) "
            "VALUES (?, 35, 'F', 1, 0, ?)",
            (name, standing),
        )
        aid = int(cur.lastrowid)
        conn.execute(
            "INSERT OR REPLACE INTO agent_state(agent_id, money_cents) VALUES (?, ?)",
            (aid, cash),
        )
    conn.execute(
        "INSERT OR IGNORE INTO town_account(id, balance_cents) VALUES (1, 100000)"
    )


def test_loan_cosign_conserves_money_and_respects_cooldown(tmp_path):
    p = tmp_path / "cg_loan.db"
    conn = dbmod.connect(p)
    _seed_residents(conn)

    # Alice trusts Bob strongly and reliably
    trust_ledger.adjust_trust(
        conn, 1, 2, day=1, trust_delta=25.0, reliability_delta=15.0, reason="friend"
    )
    conn.execute(
        """
        INSERT INTO loans(
            lender_id, borrower_id, principal_cents, remaining_cents,
            weekly_payment_cents, started_tick, missed_weeks, status
        ) VALUES (3, 2, 50000, 40000, 10000, 0, 2, 'active')
        """
    )
    before_total = _total_money(conn)

    res1 = civic_guarantees.daily_civic_guarantees(conn, day=10, tick=240)
    assert res1["loans_rescued"] == 1
    assert res1["loan_backed_cents"] == 10_000
    assert _total_money(conn) == before_total

    loan = conn.execute("SELECT remaining_cents, missed_weeks, status FROM loans WHERE id=1").fetchone()
    assert int(loan["remaining_cents"]) == 30_000
    assert int(loan["missed_weeks"]) == 1
    assert loan["status"] == "active"

    # Alice earned +1 standing for preventing default
    standing = conn.execute("SELECT standing FROM agents WHERE id=1").fetchone()["standing"]
    assert int(standing) == 6

    # Cooldown prevents immediate repeat on day 11
    res2 = civic_guarantees.daily_civic_guarantees(conn, day=11, tick=264)
    assert res2["loans_rescued"] == 0
    assert _total_money(conn) == before_total
    conn.close()


def test_peace_bond_uses_hotspots_mediators_and_reconciliation(tmp_path):
    p = tmp_path / "cg_peace.db"
    conn = dbmod.connect(p)
    _seed_residents(conn)

    # Escalating mutual feud between Bob (2) and Cara (3)
    trust_ledger.adjust_trust(conn, 2, 3, day=5, trust_delta=-10.0, grudge_delta=25.0, reason="feud")
    trust_ledger.adjust_trust(conn, 3, 2, day=5, trust_delta=-10.0, grudge_delta=22.0, reason="feud")
    # Both trust Alice (1) highly
    trust_ledger.adjust_trust(conn, 2, 1, day=5, trust_delta=20.0, reason="ally")
    trust_ledger.adjust_trust(conn, 3, 1, day=5, trust_delta=22.0, reason="ally")

    before_total = _total_money(conn)
    purse_before = int(conn.execute("SELECT balance_cents FROM town_account WHERE id=1").fetchone()["balance_cents"])

    res = civic_guarantees.daily_civic_guarantees(conn, day=12, tick=288)
    assert res["peace_bonds_posted"] == 1
    assert res["peace_bond_cents"] == civic_guarantees.PEACE_BOND_CENTS
    assert _total_money(conn) == before_total

    purse_after = int(conn.execute("SELECT balance_cents FROM town_account WHERE id=1").fetchone()["balance_cents"])
    assert purse_after == purse_before + civic_guarantees.PEACE_BOND_CENTS

    truce_count = int(conn.execute("SELECT COUNT(*) AS n FROM reconciliation_truces").fetchone()["n"])
    assert truce_count == 1

    grudge_after = float(
        conn.execute("SELECT grudge FROM trust_scores WHERE a_id=2 AND b_id=3").fetchone()["grudge"]
    )
    assert grudge_after < 25.0
    conn.close()


def test_fragile_strain_and_api_cli(tmp_path, capsys):
    p = tmp_path / "cg_api.db"
    conn = dbmod.connect(p)
    _seed_residents(conn)

    # High trust, low reliability tie: Alice (1) -> Dan (4)
    trust_ledger.adjust_trust(
        conn, 1, 4, day=2, trust_delta=20.0, reliability_delta=-15.0, reason="flaky"
    )
    res = civic_guarantees.daily_civic_guarantees(conn, day=15, tick=360)
    assert res["strain_alerts"] == 1
    conn.commit()
    conn.close()

    client = TestClient(create_app(p))
    resp = client.get("/api/civic/guarantees?limit=10")
    assert resp.status_code == 200
    data = resp.json()
    assert data["summary"]["strain_alerts"] == 1
    assert len(data["guarantees"]) == 1
    assert data["guarantees"][0]["kind"] == "fragile_strain"

    rc = cli.main(["--db", str(p), "civic-guarantees", "--limit", "5"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "Civic Guarantees:" in out
    assert "fragile_strain" in out
