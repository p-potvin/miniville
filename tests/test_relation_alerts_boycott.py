"""Tests for latest_boycott headline in relation_alerts.relation_storylines."""
from miniville import db as dbmod
from miniville import relation_alerts


def test_relation_storylines_surfaces_active_boycott(tmp_path):
    conn = dbmod.connect(tmp_path / "t.db")
    try:
        conn.execute(
            "INSERT INTO places (name, kind, district, capacity, tags) VALUES ('Main Diner', 'food', 'Center', 20, '[]')"
        )
        pid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute("INSERT INTO groups (name, kind, venue_id) VALUES ('Dock Crew', 'club', ?)", (pid,))
        gid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            "INSERT INTO boycotts (group_id, place_id, started_day, until_day, reason) VALUES (?, ?, 4, 30, 'grudge')",
            (gid, pid),
        )
        s = relation_alerts.relation_storylines(conn)
        assert s["latest_boycott"]["group_name"] == "Dock Crew"
        assert s["latest_boycott"]["place_name"] == "Main Diner"
        assert any("Boycott: Dock Crew is boycotting Main Diner." in h for h in s["headlines"])
    finally:
        conn.close()
