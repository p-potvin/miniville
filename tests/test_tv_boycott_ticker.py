"""Tests for active BOYCOTT alert on the TV broadcast ticker."""
from miniville import db as dbmod
from miniville import tv


def test_tv_ticker_broadcasts_active_boycott(tmp_path):
    conn = dbmod.connect(tmp_path / "t.db")
    try:
        conn.execute(
            "INSERT INTO places (name, kind, district, capacity, tags) VALUES ('Harbor Pub', 'food', 'Harbor', 20, '[]')"
        )
        pid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute("INSERT INTO groups (name, kind, venue_id) VALUES ('Bakers Union', 'club', ?)", (pid,))
        gid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            "INSERT INTO boycotts (group_id, place_id, started_day, until_day, reason) VALUES (?, ?, 3, 30, 'grudge')",
            (gid, pid),
        )
        items = tv._broadcast_ticker(conn, tick=3 * 48)
        alerts = [it for it in items if it.get("kind") == "boycott"]
        assert len(alerts) == 1
        assert alerts[0]["badge"] == "✊ BOYCOTT"
        assert "Bakers Union" in alerts[0]["text"]
        assert "Harbor Pub" in alerts[0]["text"]
        assert alerts[0]["place_id"] == pid
    finally:
        conn.close()
