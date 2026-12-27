"""Tests for Bounded Snapshot Retention (v1.63)."""
from __future__ import annotations

from miniville import db as dbmod, relation_snapshot_prune


def test_prune_old_snapshots_keeps_latest_days(tmp_path):
    p = tmp_path / "rsp.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Alice', 30, 'F', 1, 0)")
    c.execute("CREATE TABLE IF NOT EXISTS social_cliques (id INTEGER PRIMARY KEY AUTOINCREMENT, day INTEGER, name TEXT, size INTEGER)")
    c.execute("CREATE TABLE IF NOT EXISTS clique_members (clique_id INTEGER, agent_id INTEGER)")
    for d in (1, 8, 15, 22):
        c.execute("INSERT INTO social_cliques (day, name, size) VALUES (?, ?, 3)", (d, f"Circle {d}"))
        cid = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        c.execute("INSERT INTO clique_members (clique_id, agent_id) VALUES (?, 1)", (cid,))
    c.commit()

    res = relation_snapshot_prune.prune_old_snapshots(c, keep=2)
    assert res["cliques_pruned"] == 2
    remaining = [r["day"] for r in c.execute("SELECT day FROM social_cliques ORDER BY day").fetchall()]
    assert remaining == [15, 22]
    assert c.execute("SELECT COUNT(*) AS n FROM clique_members").fetchone()["n"] == 2
    c.close()
