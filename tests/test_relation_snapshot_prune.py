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


def test_prune_old_snapshots_clears_fk_references(tmp_path):
    p = tmp_path / "rsp_fk.db"
    c = dbmod.connect(p)
    dbmod.init_db(c)
    c.execute("PRAGMA foreign_keys = ON")
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Alice', 30, 'F', 1, 0)")
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Bob', 31, 'M', 1, 0)")
    c.execute(
        "CREATE TABLE IF NOT EXISTS social_cliques ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, day INTEGER NOT NULL, name TEXT NOT NULL, size INTEGER NOT NULL)"
    )
    c.execute(
        "CREATE TABLE IF NOT EXISTS clique_members ("
        "clique_id INTEGER NOT NULL REFERENCES social_cliques(id) ON DELETE CASCADE, "
        "agent_id INTEGER NOT NULL REFERENCES agents(id), PRIMARY KEY (clique_id, agent_id))"
    )
    c.execute(
        "CREATE TABLE IF NOT EXISTS gossip_items ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, day INTEGER NOT NULL, "
        "source_id INTEGER NOT NULL REFERENCES agents(id), subject_id INTEGER NOT NULL REFERENCES agents(id), "
        "clique_id INTEGER REFERENCES social_cliques(id), sentiment TEXT NOT NULL)"
    )
    c.execute(
        "CREATE TABLE IF NOT EXISTS clique_rivalries ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, day INTEGER NOT NULL, "
        "clique_a_id INTEGER NOT NULL REFERENCES social_cliques(id), "
        "clique_b_id INTEGER NOT NULL REFERENCES social_cliques(id))"
    )
    c.execute(
        "CREATE TABLE IF NOT EXISTS clique_gatherings ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, day INTEGER NOT NULL, "
        "clique_id INTEGER NOT NULL REFERENCES social_cliques(id))"
    )
    clique_ids = []
    for d in (1, 8, 15, 22):
        c.execute("INSERT INTO social_cliques (day, name, size) VALUES (?, ?, 2)", (d, f"Circle {d}"))
        cid = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        clique_ids.append(cid)
        c.execute("INSERT INTO clique_members (clique_id, agent_id) VALUES (?, 1)", (cid,))
    c.execute("INSERT INTO gossip_items (day, source_id, subject_id, clique_id, sentiment) VALUES (1, 1, 2, ?, 'rumor')", (clique_ids[0],))
    c.execute("INSERT INTO clique_rivalries (day, clique_a_id, clique_b_id) VALUES (1, ?, ?)", (clique_ids[0], clique_ids[2]))
    c.execute("INSERT INTO clique_gatherings (day, clique_id) VALUES (1, ?)", (clique_ids[0],))
    c.commit()

    res = relation_snapshot_prune.prune_old_snapshots(c, keep=2)
    assert res["cliques_pruned"] == 2
    assert c.execute("SELECT clique_id FROM gossip_items").fetchone()["clique_id"] is None
    assert c.execute("SELECT COUNT(*) AS n FROM clique_rivalries").fetchone()["n"] == 0
    assert c.execute("SELECT COUNT(*) AS n FROM clique_gatherings").fetchone()["n"] == 0
    remaining = [r["day"] for r in c.execute("SELECT day FROM social_cliques ORDER BY day").fetchall()]
    assert remaining == [15, 22]
    c.close()
