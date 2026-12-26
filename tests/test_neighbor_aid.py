"""Tests for Clique & High-Trust Mutual Aid Fund (v1.16)."""
from __future__ import annotations

from miniville import db as dbmod, neighbor_aid, trust_ledger


def test_mutual_aid_is_strictly_conserved_and_builds_trust(tmp_path):
    p = tmp_path / "na.db"
    c = dbmod.connect(p)
    ids = []
    for nm, cents in (("Helper", 15000), ("Friend", 800)):
        c.execute(
            "INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 33, 'F', 1, 0)",
            (nm,),
        )
        aid = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        c.execute("INSERT INTO agent_state (agent_id, money_cents) VALUES (?, ?)", (aid, cents))
        ids.append(aid)
    helper, rec = ids

    trust_ledger.adjust_trust(c, helper, rec, day=1, trust_delta=20.0, reason="friend")
    c.commit()

    before = c.execute("SELECT SUM(money_cents) AS n FROM agent_state").fetchone()["n"]
    res = neighbor_aid.daily_mutual_aid(c, day=2)
    after = c.execute("SELECT SUM(money_cents) AS n FROM agent_state").fetchone()["n"]

    assert res["held"] is True and res["count"] == 1 and res["total_cents"] == 1000
    assert after == before  # 100% conserved

    rec_trust = c.execute(
        "SELECT trust, reliability FROM trust_scores WHERE a_id=? AND b_id=?", (rec, helper)
    ).fetchone()
    assert rec_trust["trust"] == 54.0 and rec_trust["reliability"] == 54.0

    # Idempotent same day
    assert neighbor_aid.daily_mutual_aid(c, day=2)["reason"] == "already_run"
    c.close()
