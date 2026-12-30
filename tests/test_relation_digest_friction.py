"""Tests for boycott and elevated crime friction signals in relation_digest."""
from miniville import db as dbmod
from miniville import hardship_events, relation_digest


def test_relation_digest_reports_boycotts_and_crime_pressure(tmp_path):
    conn = dbmod.connect(tmp_path / "t.db")
    try:
        hardship_events.ensure_hardship_schema(conn)
        conn.execute(
            "INSERT INTO places (name, kind, district, capacity, tags) VALUES ('Shop', 'shop', 'Center', 10, '[]')"
        )
        pid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            "INSERT INTO groups (name, kind, venue_id) VALUES ('Club', 'club', ?)", (pid,)
        )
        gid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            "INSERT INTO boycotts (group_id, place_id, started_day, until_day, reason) VALUES (?, ?, 1, 30, 'grudge')",
            (gid, pid),
        )
        conn.execute(
            "INSERT INTO hardship_events (day, kind, a_id, b_id, amount_cents, summary) "
            "VALUES (4, 'price_squeeze', NULL, NULL, 0, 'S1')"
        )
        conn.execute(
            "INSERT INTO hardship_events (day, kind, a_id, b_id, amount_cents, summary) "
            "VALUES (5, 'feud_flareup', NULL, NULL, 0, 'F1')"
        )

        digest = relation_digest.build_relation_digest(conn)
        assert digest["boycotts_active"] == 1
        assert digest["crime_elevated"] is True
        text = relation_digest.format_relation_digest(digest)
        assert "Friction:" in text
        assert "1 active boycott(s)" in text
        assert "elevated theft risk" in text
    finally:
        conn.close()
