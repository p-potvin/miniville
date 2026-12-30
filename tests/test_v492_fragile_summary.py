"""Tests for v4.92 fragile_summary in trust_fragile."""
from __future__ import annotations

from miniville import db as dbmod, trust_fragile, trust_ledger


def _add_adult(c, name: str) -> int:
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (name,))
    return int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])


def test_fragile_summary_counts_loan_defaults(tmp_path):
    p = tmp_path / "tf_v492.db"
    c = dbmod.connect(p)
    a, b = _add_adult(c, "Lender"), _add_adult(c, "Borrower")
    trust_ledger.adjust_trust(c, a, b, day=1, trust_delta=25.0, reliability_delta=-20.0, reason="default")
    c.execute(
        """INSERT INTO loans
           (lender_id, borrower_id, principal_cents, remaining_cents, weekly_payment_cents, status)
           VALUES (?, ?, 1000, 1000, 200, 'defaulted')""",
        (a, b),
    )
    c.commit()

    summ = trust_fragile.fragile_summary(c, limit=10)
    assert summ["total"] == 1
    assert summ["loan_default_count"] == 1
    assert summ["most_fragile"]["a_name"] == "Lender"
    assert summ["most_fragile"]["b_name"] == "Borrower"
    c.close()
