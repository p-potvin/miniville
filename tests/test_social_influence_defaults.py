"""Tests for loan-default drag on social_influence.top_social_pillars."""
from miniville import db as dbmod
from miniville import social_influence, trust_ledger


def test_loan_defaults_reduce_social_capital_in_pillars(tmp_path):
    conn = dbmod.connect(tmp_path / "t.db")
    try:
        trust_ledger.ensure_trust_schema(conn)
        ids = []
        for name in ("Clean Pillar", "Defaulted Pillar", "Voter 1", "Voter 2"):
            conn.execute(
                "INSERT INTO agents (name, age, alive, is_child, standing) VALUES (?, 35, 1, 0, 50)",
                (name,),
            )
            ids.append(conn.execute("SELECT last_insert_rowid()").fetchone()[0])

        clean, defaulted, v1, v2 = ids
        for v in (v1, v2):
            conn.execute(
                "INSERT INTO trust_scores (a_id, b_id, trust, reliability, grudge) VALUES (?, ?, 70.0, 65.0, 0.0)",
                (v, clean),
            )
            conn.execute(
                "INSERT INTO trust_scores (a_id, b_id, trust, reliability, grudge) VALUES (?, ?, 70.0, 65.0, 0.0)",
                (v, defaulted),
            )

        conn.execute(
            """INSERT INTO loans (lender_id, borrower_id, principal_cents, remaining_cents,
               weekly_payment_cents, started_tick, missed_weeks, status)
               VALUES (?, ?, 10000, 10000, 1000, 0, 4, 'defaulted')""",
            (v1, defaulted),
        )

        pillars = social_influence.top_social_pillars(conn, limit=5)
        by_id = {p["agent_id"]: p for p in pillars}
        assert by_id[clean]["social_capital"] == 4.0
        assert by_id[defaulted]["loan_defaults"] == 1
        assert by_id[defaulted]["social_capital"] == 1.0
        assert pillars[0]["agent_id"] == clean
    finally:
        conn.close()
