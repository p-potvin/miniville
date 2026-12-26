"""Tests for trust_ledger hooks inside favors.py and conflict.py (v1.07)."""
from __future__ import annotations

import random

from miniville import conflict, db as dbmod, favors, trust_ledger


def test_favor_repay_and_slander_update_trust(tmp_path):
    p = tmp_path / "th_fc.db"
    c = dbmod.connect(p)
    ids = []
    for nm in ("Alice", "Bob"):
        c.execute(
            "INSERT INTO agents (name, age, sex, alive, is_child, standing) VALUES (?, 30, 'F', 1, 0, 10)",
            (nm,),
        )
        aid = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        c.execute("INSERT INTO agent_state (agent_id, mood, social) VALUES (?, 'delighted', 50)", (aid,))
        ids.append(aid)
    a, b = ids

    # Repaid favor boosts creditor -> debtor trust & reliability
    c.execute(
        "INSERT INTO debts (debtor_id, creditor_id, kind, created_tick) VALUES (?, ?, 'loaned a few dollars', 10)",
        (a, b),
    )
    old_repay = favors.P_REPAY
    favors.P_REPAY = 1.0
    try:
        favors.maybe_repay_debt(c, a, b, place_id=1, tick=48 * 2, tone="warm", r=random.Random(0))
    finally:
        favors.P_REPAY = old_repay
    row = c.execute("SELECT trust, reliability FROM trust_scores WHERE a_id=? AND b_id=?", (b, a)).fetchone()
    assert row is not None and row["trust"] > 50.0 and row["reliability"] > 50.0

    # Slander damages target -> speaker trust and raises grudge
    c.execute(
        "INSERT INTO relationships (a_id, b_id, familiarity, affinity, label) VALUES (?, ?, 50, -35, 'rival')",
        (min(a, b), max(a, b)),
    )
    c.commit()
    old_p = conflict.SLANDER_P_DAY
    conflict.SLANDER_P_DAY = 1.0
    try:
        told = conflict.slanders(c, tick=48 * 3, seed="slander-test")
    finally:
        conflict.SLANDER_P_DAY = old_p
    assert told == 1
    grudge_max = c.execute("SELECT MAX(grudge) AS g FROM trust_scores").fetchone()["g"]
    assert grudge_max >= 6.0
    c.close()
