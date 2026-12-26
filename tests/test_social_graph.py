"""Tests for bounded triadic closure & introductions (v1.03)."""
from __future__ import annotations

from miniville import db as dbmod, social_graph


def test_triadic_closure_introduces_mutual_friends(tmp_path):
    p = tmp_path / "sg.db"
    c = dbmod.connect(p)
    ids = []
    for nm in ("Alice", "Bob", "Carol"):
        c.execute(
            "INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)",
            (nm,),
        )
        ids.append(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    a, b, carol = ids
    # Bob knows both Alice and Carol well; Alice and Carol are strangers
    c.execute(
        "INSERT INTO relationships (a_id, b_id, familiarity, affinity, label) VALUES (?, ?, 70, 65, 'friend')",
        (min(a, b), max(a, b)),
    )
    c.execute(
        "INSERT INTO relationships (a_id, b_id, familiarity, affinity, label) VALUES (?, ?, 70, 65, 'friend')",
        (min(b, carol), max(b, carol)),
    )
    c.commit()

    res = social_graph.daily_introductions(c, day=5, seed="sg-test")
    assert res["held"] is True and res["count"] == 1

    edge = c.execute(
        "SELECT familiarity, affinity, label FROM relationships WHERE a_id = ? AND b_id = ?",
        (min(a, carol), max(a, carol)),
    ).fetchone()
    assert edge is not None
    assert edge["familiarity"] > 0 and edge["affinity"] > 0
    assert edge["label"] == "acquaintance"

    # Idempotent on same day
    res2 = social_graph.daily_introductions(c, day=5, seed="sg-test")
    assert res2["held"] is False and res2["reason"] == "already_run"
    c.close()
