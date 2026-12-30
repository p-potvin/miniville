"""Tests for WMNV radio Polarizing bulletin wiring (v5.10)."""
from miniville import db, radio


def test_radio_bulletin_includes_polarizing_line(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    c.executemany(
        "INSERT INTO agents(id, name, alive) VALUES (?, ?, 1)",
        [(1, "Alice"), (2, "Bob"), (3, "Carol")],
    )
    c.executemany(
        "INSERT INTO trust_scores(a_id, b_id, trust, reliability, grudge, last_updated_day, reason) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(1, 3, 85.0, 80.0, 0.0, 2, "favor"), (2, 3, 25.0, 30.0, 12.0, 2, "conflict")],
    )
    c.commit()

    bulletin = radio.build_radio_civic_bulletin(c)
    matching = [line for line in bulletin["bulletins"] if line.startswith("Polarizing:")]
    assert len(matching) == 1
    assert "Carol" in matching[0]
    assert "spread 60" in matching[0]
