"""Tests for v4.94 fragile loan-default line in relation_digest."""
from __future__ import annotations

from miniville import db as dbmod, relation_digest, trust_ledger


def _add_adult(c, name: str) -> int:
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (name,))
    return int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])


def test_relation_digest_shows_fragile_loan_default(tmp_path):
    p = tmp_path / "rd_frag.db"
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

    d = relation_digest.build_relation_digest(c)
    assert d["fragile_alert"] is not None
    assert d["fragile_alert"]["loan_default_count"] == 1
    txt = relation_digest.format_relation_digest(d)
    assert "Fragile : Lender -> Borrower" in txt
    assert "1 loan default(s)" in txt
    c.close()
