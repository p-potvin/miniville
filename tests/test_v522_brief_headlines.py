"""Tests for trust_brief.relations_brief_headlines (v5.22)."""
from miniville import db, trust_brief


def test_relations_brief_headlines(tmp_path):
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
            (1, 3, 82.0, 75.0, 0.0, 2, "favor"),
            (2, 3, 28.0, 32.0, 12.0, 2, "conflict"),
            (1, 2, 65.0, 62.0, 0.0, 20, "chat"),
        ],
    )
    c.commit()

    hl = trust_brief.relations_brief_headlines(c, limit=5)
    assert any(h.startswith("Town climate:") for h in hl)
    assert any(h.startswith("Town divided on Carol") for h in hl)
    assert any(h.startswith("Top connector: Alice") for h in hl)
    assert any(h.startswith("Recent trust churn:") for h in hl)
