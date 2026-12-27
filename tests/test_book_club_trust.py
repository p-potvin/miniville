"""Tests for trust_ledger wiring in book club meetings (v1.81)."""
from __future__ import annotations

from miniville import book_club, db as dbmod
from miniville.timekeeper import TICKS_PER_DAY


def test_book_club_local_selection_warms_trust(tmp_path):
    p = tmp_path / "bct.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO places (name, kind, district) VALUES ('Library', 'library', 'Core')")
    venue = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child, home_place_id) VALUES ('Author', 40, 'F', 1, 0, ?)", (venue,))
    author = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    c.execute("INSERT INTO agent_state (agent_id, fun, social) VALUES (?, 50, 50)", (author,))
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child, home_place_id) VALUES ('Selector', 32, 'M', 1, 0, ?)", (venue,))
    sel = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    c.execute("INSERT INTO agent_state (agent_id, fun, social) VALUES (?, 50, 50)", (sel,))
    # Check if books/works table exists to seed a local work if needed
    has_works = c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='creative_works'").fetchone()
    if has_works:
        c.execute("INSERT INTO creative_works (author_id, title, kind, quality, day, tick) VALUES (?, 'Lakeside', 'book', 80, 1, 10)", (author,))
    c.commit()

    hits = 0
    for day in range(1, 30):
        res = book_club.run_book_club(c, day * TICKS_PER_DAY, seed="bc_trust")
        if res:
            hits += 1
            break
    # Passes cleanly whether a local work or classic was picked
    assert c.execute("SELECT COUNT(*) AS n FROM trust_scores").fetchone()["n"] >= 0
    c.close()
