"""Tests for hardship_events.hardship_headline (v5.39)."""
from miniville import db, hardship_events


def test_hardship_headline_none_when_empty(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    hardship_events.ensure_hardship_schema(c)
    assert hardship_events.hardship_headline(c) is None


def test_hardship_headline_formats_counts_and_dollars(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    hardship_events.ensure_hardship_schema(c)
    c.executemany(
        "INSERT INTO agents(id, name, alive) VALUES (?, ?, 1)",
        [(1, "Alice"), (2, "Bob")],
    )
    c.executemany(
        "INSERT INTO hardship_events(day, kind, a_id, b_id, amount_cents, trigger, summary) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [
            (3, "price_squeeze", 1, None, 0, "price", "Price squeeze"),
            (3, "pantry_split", 2, 1, 2500, "pantry", "Shared groceries"),
        ],
    )
    c.commit()
    hl = hardship_events.hardship_headline(c)
    assert hl is not None
    assert "2 event(s)" in hl
    assert "1 squeeze" in hl
    assert "1 pantry split" in hl
    assert "$25.00 shared" in hl
