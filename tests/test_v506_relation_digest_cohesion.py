"""Tests for relation_digest climate & top grudge reason wiring (v5.06)."""
from miniville import db, relation_digest


def test_relation_digest_includes_climate_and_grudge_reason(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    c.executemany(
        "INSERT INTO agents(id, name, alive) VALUES (?, ?, 1)",
        [(1, "Alice"), (2, "Bob"), (3, "Carol")],
    )
    c.executemany(
        "INSERT INTO trust_scores(a_id, b_id, trust, reliability, grudge, last_updated_day, reason) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [
            (1, 2, 70.0, 68.0, 0.0, 2, "favor"),
            (2, 1, 68.0, 65.0, 0.0, 2, "favor"),
            (1, 3, 30.0, 35.0, 14.0, 3, "default"),
        ],
    )
    c.commit()

    digest = relation_digest.build_relation_digest(c)
    assert digest["climate"] is not None
    assert digest["climate"]["climate"] == "strained"
    assert digest["top_grudge_reason"] is not None
    assert digest["top_grudge_reason"]["reason"] == "default"

    text = relation_digest.format_relation_digest(digest)
    assert "Climate :" in text
    assert "strained" in text
    assert "Grudge  : top reason 'default'" in text
