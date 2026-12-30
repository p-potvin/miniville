"""Tests for tone and net_sentiment display in CLI gossip-pulse."""
from miniville import cli, gossip
from miniville import db as dbmod


def test_cli_gossip_pulse_shows_tone_and_net(tmp_path, capsys):
    db_path = tmp_path / "t.db"
    conn = dbmod.connect(db_path)
    try:
        gossip.ensure_gossip_schema(conn)
        conn.execute("INSERT INTO agents (name, age, alive, is_child, standing) VALUES ('Nora', 29, 1, 0, 55)")
        aid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            "INSERT INTO gossip_items (day, source_id, subject_id, sentiment, reach_count, trust_delta, summary) "
            "VALUES (4, ?, ?, 'positive', 3, 1.5, 'Helped out')",
            (aid, aid),
        )
        conn.commit()
    finally:
        conn.close()

    rc = cli.main(["--db", str(db_path), "gossip-pulse", "--limit", "5"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "Nora [praised]" in out
    assert "net +1" in out
