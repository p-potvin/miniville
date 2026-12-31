"""Tests for civic_guarantees.guarantees_headline (v5.40)."""
from miniville import civic_guarantees, db


def test_guarantees_headline_none_when_empty(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    civic_guarantees.ensure_civic_guarantees_schema(c)
    assert civic_guarantees.guarantees_headline(c) is None


def test_guarantees_headline_formats_totals(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    civic_guarantees.ensure_civic_guarantees_schema(c)
    c.executemany(
        "INSERT INTO agents(id, name, alive) VALUES (?, ?, 1)",
        [(1, "Alice"), (2, "Bob")],
    )
    c.executemany(
        "INSERT INTO civic_guarantees(day, kind, guarantor_id, beneficiary_id, amount_cents, summary) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        [
            (4, "loan_cosign", 1, 2, 10000, "Cosigned loan"),
            (5, "peace_bond", 1, 2, 5000, "Posted bond"),
        ],
    )
    c.commit()
    hl = civic_guarantees.guarantees_headline(c)
    assert hl is not None
    assert "1 loan(s) rescued" in hl
    assert "1 peace bond(s)" in hl
    assert "$150.00 backed" in hl
