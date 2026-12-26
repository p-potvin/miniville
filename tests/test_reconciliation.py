"""Tests for mediator-brokered reconciliation & truces (v1.12)."""
from __future__ import annotations

from miniville import db as dbmod, reconciliation, trust_ledger


def test_mediator_brokers_truce_and_lowers_grudge(tmp_path):
    p = tmp_path / "rec.db"
    c = dbmod.connect(p)
    ids = []
    for nm in ("Alice", "Bob", "Mayor"):
        c.execute(
            "INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 35, 'F', 1, 0)",
            (nm,),
        )
        ids.append(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    a, b, mediator = ids

    # Alice & Bob have a strong grudge
    c.execute(
        "INSERT INTO relationships (a_id, b_id, familiarity, affinity, label) VALUES (?, ?, 50, -30, 'rival')",
        (min(a, b), max(a, b)),
    )
    trust_ledger.adjust_trust(c, a, b, day=1, trust_delta=-15, grudge_delta=25, reason="slander")
    trust_ledger.adjust_trust(c, b, a, day=1, trust_delta=-12, grudge_delta=20, reason="slander")

    # Both trust the Mediator highly
    trust_ledger.adjust_trust(c, a, mediator, day=1, trust_delta=25, reason="mentor")
    trust_ledger.adjust_trust(c, b, mediator, day=1, trust_delta=20, reason="favor")
    c.commit()

    res = reconciliation.daily_reconciliations(c, day=2)
    assert res["held"] is True and res["truces"] == 1

    ab = c.execute("SELECT trust, grudge FROM trust_scores WHERE a_id=? AND b_id=?", (a, b)).fetchone()
    assert ab["grudge"] == 15.0  # 25 - 10
    assert ab["trust"] == 41.0   # 35 + 6

    aff = c.execute("SELECT affinity FROM relationships WHERE a_id=? AND b_id=?", (min(a, b), max(a, b))).fetchone()["affinity"]
    assert aff == -22.0  # -30 + 8

    # Idempotent same day
    assert reconciliation.daily_reconciliations(c, day=2)["reason"] == "already_run"
    c.close()
