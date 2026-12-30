"""Tests for v4.98 fragile tie loan-default alert on TV ticker."""
from __future__ import annotations

from miniville import db as dbmod, trust_ledger, tv


def _add_adult(c, name: str) -> int:
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (name,))
    return int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])


def test_tv_ticker_shows_fragile_tie_alert(tmp_path):
    p = tmp_path / "tv_frag.db"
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

    items = tv._broadcast_ticker(c, tick=48)
    hits = [it for it in items if it.get("kind") == "fragile_tie"]
    assert len(hits) == 1
    assert hits[0]["badge"] == "⚠️ FRAGILE TIE"
    assert "Lender -> Borrower" in hits[0]["text"]
    assert "1 loan default(s)" in hits[0]["text"]
    c.close()
