"""Tests for v4.65 clique_rivalry_summary(conn, limit=...) signature and clamping."""
from __future__ import annotations

from miniville import clique_rivalry, db as dbmod


def test_clique_rivalry_summary_accepts_limit(tmp_path):
    p = tmp_path / "cr_v465.db"
    c = dbmod.connect(p)
    clique_rivalry.ensure_clique_rivalry_schema(c)
    cids = []
    for nm in ("Alpha", "Beta", "Gamma"):
        c.execute(
            "INSERT INTO social_cliques (day, name, size, avg_affinity, avg_trust, summary) VALUES (1, ?, 2, 50, 50, '')",
            (nm,),
        )
        cids.append(int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]))
    c.execute(
        "INSERT INTO clique_rivalries (day, clique_a_id, clique_b_id, grudge_edges, avg_grudge, summary) VALUES (1, ?, ?, 3, 18.0, 'Alpha vs Beta')",
        (cids[0], cids[1]),
    )
    c.execute(
        "INSERT INTO clique_rivalries (day, clique_a_id, clique_b_id, grudge_edges, avg_grudge, summary) VALUES (1, ?, ?, 1, 8.0, 'Beta vs Gamma')",
        (cids[1], cids[2]),
    )
    c.commit()

    one = clique_rivalry.clique_rivalry_summary(c, limit=1)
    assert one["total_rivalries"] == 1
    assert one["escalated"] is True
    assert one["rivalries"][0]["clique_a_name"] == "Alpha"

    all_items = clique_rivalry.clique_rivalry_summary(c, limit=10)
    assert all_items["total_rivalries"] == 2
    c.close()
