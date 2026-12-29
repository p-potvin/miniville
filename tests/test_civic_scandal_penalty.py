"""Tests for loan-default and court-penalty deductions in civic_reputation."""
from miniville import civic_reputation, courts
from miniville import db as dbmod


def test_scandal_and_default_penalties_reduce_civic_bonus(tmp_path):
    conn = dbmod.connect(tmp_path / "t.db")
    try:
        courts.ensure_courts_schema(conn)
        conn.execute(
            "INSERT INTO agents (name, age, alive, is_child, standing) VALUES ('Alex', 35, 1, 0, 50)"
        )
        aid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

        clean = civic_reputation.civic_record(conn, aid, day=20)
        assert clean["loan_defaults"] == 0
        assert clean["court_penalties"] == 0
        assert clean["civic_bonus"] == 0.0

        # 2 defaulted loans -> -0.70 penalty
        for i in range(2):
            conn.execute(
                """INSERT INTO loans
                   (lender_id, borrower_id, principal_cents, remaining_cents,
                    weekly_payment_cents, started_tick, missed_weeks, status)
                   VALUES (1, ?, 10000, 10000, 1000, 0, 4, 'defaulted')""",
                (aid,),
            )
        # 2 court convictions -> -0.50 penalty
        conn.execute(
            """INSERT INTO court_cases (day, year, kind, defendant_id, verdict, summary)
               VALUES (15, 1, 'dispute', ?, 'restitution_ordered', 'ordered')""",
            (aid,),
        )
        conn.execute(
            """INSERT INTO court_cases (day, year, kind, defendant_id, verdict, summary)
               VALUES (18, 1, 'dispute', ?, 'community_service', 'service')""",
            (aid,),
        )

        scarred = civic_reputation.civic_record(conn, aid, day=20)
        assert scarred["loan_defaults"] == 2
        assert scarred["court_penalties"] == 2
        assert abs(scarred["civic_bonus"] - (-1.20)) < 1e-9

        # Caps hold even with many defaults/convictions
        for _ in range(5):
            conn.execute(
                """INSERT INTO loans
                   (lender_id, borrower_id, principal_cents, remaining_cents,
                    weekly_payment_cents, started_tick, missed_weeks, status)
                   VALUES (1, ?, 5000, 5000, 500, 0, 4, 'defaulted')""",
                (aid,),
            )
            conn.execute(
                """INSERT INTO court_cases (day, year, kind, defendant_id, verdict, summary)
                   VALUES (19, 1, 'dispute', ?, 'restitution_ordered', 'repeat')""",
                (aid,),
            )

        capped = civic_reputation.civic_record(conn, aid, day=20)
        assert capped["civic_bonus"] == -1.80
    finally:
        conn.close()
