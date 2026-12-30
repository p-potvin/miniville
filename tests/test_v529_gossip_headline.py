"""Tests for gossip_pulse.gossip_buzz_headline (v5.29)."""
from miniville import db, gossip_pulse


def _conn(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    c.executemany(
        "INSERT INTO agents(id, name, alive) VALUES (?, ?, 1)",
        [(1, "Alice"), (2, "Bob"), (3, "Carol")],
    )
    c.commit()
    return c


def test_gossip_buzz_headline_none_when_empty(tmp_path):
    c = _conn(tmp_path)
    assert gossip_pulse.gossip_buzz_headline(c) is None


def test_gossip_buzz_headline_prefers_embattled(tmp_path):
    c = _conn(tmp_path)
    c.execute(
        """CREATE TABLE IF NOT EXISTS gossip_items (
               id INTEGER PRIMARY KEY AUTOINCREMENT,
               day INTEGER NOT NULL,
               source_id INTEGER NOT NULL,
               subject_id INTEGER NOT NULL,
               clique_id INTEGER,
               sentiment TEXT NOT NULL,
               reach_count INTEGER NOT NULL DEFAULT 1,
               summary TEXT NOT NULL DEFAULT ''
           )"""
    )
    c.executemany(
        "INSERT INTO gossip_items(day, source_id, subject_id, sentiment, reach_count, summary) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        [
            (3, 1, 2, "negative", 5, "Missed a payment"),
            (3, 1, 3, "positive", 2, "Helped a neighbor"),
        ],
    )
    c.commit()
    hl = gossip_pulse.gossip_buzz_headline(c)
    assert hl is not None
    assert "Bob is embattled" in hl
    assert "reach 5" in hl
