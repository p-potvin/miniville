"""Tests for boycotts_active and Civic Friction headline in gazette_brief."""
from miniville import db as dbmod
from miniville import gazette_brief


def test_gazette_brief_surfaces_active_boycotts(tmp_path):
    conn = dbmod.connect(tmp_path / "t.db")
    try:
        conn.execute(
            "INSERT INTO places (name, kind, district, capacity, tags) VALUES ('Shop', 'shop', 'Center', 10, '[]')"
        )
        pid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute("INSERT INTO groups (name, kind, venue_id) VALUES ('Club', 'club', ?)", (pid,))
        gid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            "INSERT INTO boycotts (group_id, place_id, started_day, until_day, reason) VALUES (?, ?, 1, 20, 'grudge')",
            (gid, pid),
        )
        brief = gazette_brief.build_civic_brief(conn, limit=3)
        assert brief["boycotts_active"] == 1
        assert any(h.startswith("Civic Friction:") for h in brief["headlines"])
    finally:
        conn.close()
