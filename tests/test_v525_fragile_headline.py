"""Tests for trust_fragile.fragile_headline (v5.25)."""
from miniville import db, trust_fragile


def _conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    c.executemany(
        "INSERT INTO agents(id, name, alive) VALUES (?, ?, 1)",
        [(1, "Alice"), (2, "Bob")],
    )
    c.commit()
    return c


def test_fragile_headline_none_when_solid(tmp_path):
    c = _conn(tmp_path)
    c.execute(
        "INSERT INTO trust_scores(a_id, b_id, trust, reliability, grudge, last_updated_day, reason) "
        "VALUES (1, 2, 70.0, 68.0, 0.0, 1, 'favor')"
    )
    c.commit()
    assert trust_fragile.fragile_headline(c) is None


def test_fragile_headline_reports_gap_and_default(tmp_path):
    c = _conn(tmp_path)
    c.execute(
        "INSERT INTO trust_scores(a_id, b_id, trust, reliability, grudge, last_updated_day, reason) "
        "VALUES (1, 2, 72.0, 32.0, 0.0, 2, 'favor')"
    )
    c.execute(
        "INSERT INTO loans(lender_id, borrower_id, principal_cents, remaining_cents, "
        "weekly_payment_cents, status) VALUES (1, 2, 5000, 5000, 500, 'defaulted')"
    )
    c.commit()
    hl = trust_fragile.fragile_headline(c)
    assert hl is not None
    assert "Alice -> Bob" in hl
    assert "gap 40" in hl
    assert "1 loan default(s)" in hl
