"""Tests for Boycott Watch bulletin on WMNV 94.3 FM radio."""
from miniville import db as dbmod
from miniville import radio


def test_radio_bulletin_reports_active_boycott(tmp_path):
    conn = dbmod.connect(tmp_path / "t.db")
    try:
        conn.execute(
            "INSERT INTO places (name, kind, district, capacity, tags) VALUES ('Corner Diner', 'food', 'Center', 20, '[]')"
        )
        pid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            "INSERT INTO groups (name, kind, venue_id) VALUES ('Dock Guild', 'club', ?)", (pid,)
        )
        gid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            "INSERT INTO boycotts (group_id, place_id, started_day, until_day, reason) VALUES (?, ?, 2, 30, 'grudge')",
            (gid, pid),
        )
        res = radio.build_radio_civic_bulletin(conn)
        watch = [b for b in res["bulletins"] if b.startswith("Boycott Watch:")]
        assert len(watch) == 1
        assert "Dock Guild" in watch[0]
        assert "Corner Diner" in watch[0]
    finally:
        conn.close()
