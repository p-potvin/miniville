"""Tests for Trust-to-Standing Reputation Bridge (v1.15)."""
from __future__ import annotations

from miniville import db as dbmod, reputation_bridge, trust_ledger


def test_reputation_bridge_adjusts_standing_from_trust(tmp_path):
    p = tmp_path / "rb.db"
    c = dbmod.connect(p)
    ids = []
    for nm in ("Rater", "Beloved", "Disliked"):
        c.execute(
            "INSERT INTO agents (name, age, sex, alive, is_child, standing) VALUES (?, 32, 'F', 1, 0, 10)",
            (nm,),
        )
        ids.append(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    rater, beloved, disliked = ids

    trust_ledger.adjust_trust(c, rater, beloved, day=5, trust_delta=25, reason="favor_repaid")
    trust_ledger.adjust_trust(c, rater, disliked, day=5, trust_delta=-20, grudge_delta=20, reason="slander")
    c.commit()

    res = reputation_bridge.daily_reputation_sync(c, day=5)
    assert res["lifted"] == 1 and res["lowered"] == 1

    s_beloved = c.execute("SELECT standing FROM agents WHERE id=?", (beloved,)).fetchone()["standing"]
    s_disliked = c.execute("SELECT standing FROM agents WHERE id=?", (disliked,)).fetchone()["standing"]
    assert s_beloved == 11.0
    assert s_disliked == 9.0
    c.close()
