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


def test_cross_clique_summit_cools_rivalry_links(tmp_path):
    from miniville import clique_rivalry, coalitions
    p = tmp_path / "summit.db"
    c = dbmod.connect(p)
    ids = []
    for nm in ("A1", "A2", "A3", "B1", "B2", "B3", "Bridge"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 38, 'F', 1, 0)", (nm,))
        ids.append(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    a1, a2, a3, b1, b2, b3, bridge = ids
    for x, y in ((a1, a2), (a2, a3), (a1, a3), (b1, b2), (b2, b3), (b1, b3)):
        c.execute(
            "INSERT INTO relationships (a_id, b_id, familiarity, affinity, label) VALUES (?, ?, 80, 75, 'friend')",
            (min(x, y), max(x, y)),
        )
    coalitions.recompute_coalitions(c, day=7, force=True)
    trust_ledger.adjust_trust(c, a1, b1, day=7, trust_delta=-15, grudge_delta=14.0, reason="slander")
    trust_ledger.adjust_trust(c, a1, bridge, day=7, trust_delta=20, reason="friend")
    trust_ledger.adjust_trust(c, b1, bridge, day=7, trust_delta=20, reason="friend")
    clique_rivalry.recompute_clique_rivalries(c, day=7, force=True)
    c.commit()

    res = reconciliation.maybe_cross_clique_summit(c, day=8)
    assert res["held"] is True and res["cooled"] == 1
    g = c.execute("SELECT grudge FROM trust_scores WHERE a_id=? AND b_id=?", (a1, b1)).fetchone()["grudge"]
    assert g == 8.0
    c.close()


def test_direct_apology_heals_moderate_grudge(tmp_path):
    p = tmp_path / "apol.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Alice', 30, 'F', 1, 0)")
    a = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Bob', 31, 'M', 1, 0)")
    b = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    c.execute(
        "INSERT INTO relationships (a_id, b_id, familiarity, affinity, label) VALUES (?, ?, 50, 25.0, 'friend')",
        (min(a, b), max(a, b)),
    )
    trust_ledger.adjust_trust(c, a, b, day=1, trust_delta=-4.0, grudge_delta=8.0, reason="snub")
    c.commit()

    res = reconciliation.daily_direct_apologies(c, day=2)
    assert res["held"] is True and res["apologies"] == 1
    row = c.execute("SELECT trust, grudge FROM trust_scores WHERE a_id=? AND b_id=?", (a, b)).fetchone()
    assert row["grudge"] == 3.0
    assert row["trust"] == 49.0
    c.close()
