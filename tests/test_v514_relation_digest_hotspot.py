"""Tests for relation_digest hotspot & mediator wiring (v5.14)."""
from miniville import db, relation_digest


def test_relation_digest_includes_hotspot_and_mediator(tmp_path):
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
            (1, 2, 25.0, 35.0, 14.0, 3, "conflict"),
            (2, 1, 28.0, 38.0, 12.0, 3, "conflict"),
            (1, 3, 75.0, 70.0, 0.0, 2, "favor"),
            (2, 3, 78.0, 72.0, 0.0, 2, "favor"),
        ],
    )
    c.commit()

    digest = relation_digest.build_relation_digest(c)
    ha = digest["hotspot_alert"]
    assert ha is not None
    assert ha["a_name"] == "Alice"
    assert ha["b_name"] == "Bob"
    assert ha["mutual_feud"] is True
    assert ha["best_mediator"] == "Carol"

    text = relation_digest.format_relation_digest(digest)
    assert "Hotspot : Alice vs Bob" in text
    assert "mutual feud" in text
    assert "mediator: Carol" in text
