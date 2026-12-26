"""Tests for bounded clique gossip & reputation ripple (v1.09)."""
from __future__ import annotations

from miniville import coalitions, db as dbmod, gossip, trust_ledger


def test_gossip_ripples_through_clique(tmp_path):
    p = tmp_path / "g.db"
    c = dbmod.connect(p)
    ids = []
    for nm in ("Alice", "Bob", "Carol", "Dave"):
        c.execute(
            "INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)",
            (nm,),
        )
        ids.append(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    a, b, carol, dave = ids

    # Strong circle: Alice, Bob, Carol
    for x, y in ((a, b), (b, carol), (a, carol)):
        c.execute(
            "INSERT INTO relationships (a_id, b_id, familiarity, affinity, label) VALUES (?, ?, 80, 75, 'friend')",
            (min(x, y), max(x, y)),
        )
    coalitions.recompute_coalitions(c, day=7, force=True)

    # Alice experiences slander from Dave on day 7
    trust_ledger.adjust_trust(c, a, dave, day=7, trust_delta=-10, grudge_delta=8, reason="slander")
    c.commit()

    res = gossip.daily_gossip_ripple(c, day=7, seed="g-test")
    assert res["held"] is True and res["items"] == 1 and res["ripples"] == 2

    # Bob and Carol both receive negative gossip trust shift toward Dave
    for listener in (b, carol):
        row = c.execute(
            "SELECT trust, grudge FROM trust_scores WHERE a_id=? AND b_id=?",
            (listener, dave),
        ).fetchone()
        assert row is not None
        assert row["trust"] < 50.0
        assert row["grudge"] > 0.0

    # Idempotent on same day
    res2 = gossip.daily_gossip_ripple(c, day=7, seed="g-test")
    assert res2["held"] is False and res2["reason"] == "already_run"
    c.close()
