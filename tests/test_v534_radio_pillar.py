"""Tests for WMNV radio Village pillar bulletin wiring (v5.34)."""
from miniville import db, radio


def test_radio_bulletin_includes_village_pillar(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    c.executemany(
        "INSERT INTO agents(id, name, alive, is_child, standing) VALUES (?, ?, 1, 0, 50.0)",
        [(1, "Alice"), (2, "Bob"), (3, "Carol")],
    )
    c.executemany(
        "INSERT INTO trust_scores(a_id, b_id, trust, reliability, grudge, last_updated_day, reason) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(2, 1, 78.0, 72.0, 0.0, 2, "favor"), (3, 1, 74.0, 70.0, 0.0, 2, "favor")],
    )
    c.commit()

    bulletin = radio.build_radio_civic_bulletin(c)
    matching = [line for line in bulletin["bulletins"] if line.startswith("Village pillar:")]
    assert len(matching) == 1
    assert "Alice" in matching[0]
    assert "2 trusted" in matching[0]
