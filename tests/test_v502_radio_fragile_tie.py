"""Tests for v5.02 Fragile Tie bulletin on WMNV 94.3 FM radio."""
from __future__ import annotations

from miniville import db as dbmod, radio, trust_ledger


def _add_adult(c, name: str) -> int:
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (name,))
    return int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])


def test_radio_bulletins_include_fragile_tie(tmp_path):
    p = tmp_path / "radio_frag.db"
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

    res = radio.build_radio_civic_bulletin(c)
    assert any(b.startswith("Fragile Tie: Lender -> Borrower ") for b in res["bulletins"])
    c.close()
