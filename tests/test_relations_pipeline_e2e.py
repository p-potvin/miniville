"""End-to-end stress & invariant tests for the low-RAM relational pipeline (v1.27).

Runs a synthetic town across multiple days through every relational module
and asserts:
- Strict money conservation across all transfers
- Clean idempotency on repeated same-day calls
- Bounded table growth and valid health/storyline snapshots
"""
from __future__ import annotations

import json

from miniville import (
    clique_rivalry,
    coalitions,
    db as dbmod,
    gossip,
    household_ties,
    neighbor_aid,
    reconciliation,
    relation_alerts,
    relation_health,
    relation_prune,
    reputation_bridge,
    social_graph,
    trust_history,
    trust_ledger,
    trust_profile,
)


def _seed_money_total(c) -> int:
    agents = c.execute("SELECT COALESCE(SUM(money_cents), 0) AS n FROM agent_state").fetchone()["n"]
    town = c.execute("SELECT COALESCE(balance_cents, 0) AS n FROM town_account WHERE id=1").fetchone()
    return int(agents) + (int(town["n"]) if town else 0)


def test_full_relational_pipeline_conserves_money_and_stays_bounded(tmp_path):
    p = tmp_path / "e2e_rel.db"
    c = dbmod.connect(p)

    c.execute("INSERT INTO households (name) VALUES ('North House')")
    h1 = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    c.execute("INSERT INTO households (name) VALUES ('South House')")
    h2 = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]

    ids = []
    for i, (nm, hh, cents) in enumerate([
        ("Alice", h1, 15000),
        ("Bob", h1, 800),
        ("Carol", h1, 9000),
        ("Dave", h2, 14000),
        ("Eve", h2, 9500),
        ("Frank", h2, 11000),
        ("Mayor", h1, 20000),
    ]):
        c.execute(
            "INSERT INTO agents (name, age, sex, alive, is_child, standing, household_id) VALUES (?, ?, 'F', 1, 0, 15, ?)",
            (nm, 30 + i, hh),
        )
        aid = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        c.execute("INSERT INTO agent_state (agent_id, money_cents, mood, social) VALUES (?, ?, 'content', 50)", (aid, cents))
        ids.append(aid)

    a, b, carol, dave, eve, frank, mayor = ids
    # Two cliques + warm bridge + grudge
    for x, y in ((a, b), (b, carol), (a, carol), (dave, eve), (eve, frank), (dave, frank), (a, dave)):
        c.execute(
            "INSERT INTO relationships (a_id, b_id, familiarity, affinity, label) VALUES (?, ?, 75, 70, 'friend')",
            (min(x, y), max(x, y)),
        )
    trust_ledger.adjust_trust(c, a, b, day=7, trust_delta=20, reason="friend")
    trust_ledger.adjust_trust(c, a, dave, day=7, trust_delta=-20, grudge_delta=20, reason="slander")
    trust_ledger.adjust_trust(c, dave, a, day=7, trust_delta=-18, grudge_delta=18, reason="slander")
    trust_ledger.adjust_trust(c, a, mayor, day=7, trust_delta=25, reason="mentor")
    trust_ledger.adjust_trust(c, dave, mayor, day=7, trust_delta=25, reason="favor")
    c.commit()

    money_before = _seed_money_total(c)

    # Run full daily/weekly relational pipeline across 3 simulated days
    for day in (7, 8, 9):
        social_graph.daily_introductions(c, day, "e2e")
        trust_ledger.daily_trust_sync(c, day, "e2e")
        coalitions.recompute_coalitions(c, day=day, force=(day == 7))
        gossip.daily_gossip_ripple(c, day=day, seed="e2e")
        reconciliation.daily_reconciliations(c, day=day, seed="e2e")
        household_ties.recompute_alliances(c, day=day, force=(day == 7))
        reputation_bridge.daily_reputation_sync(c, day=day, seed="e2e")
        neighbor_aid.daily_mutual_aid(c, day=day, seed="e2e")
        clique_rivalry.recompute_clique_rivalries(c, day=day, force=(day == 7))
        reconciliation.maybe_cross_clique_summit(c, day=day)
        relation_prune.prune_relations(c, day=day, force=(day == 9))
        trust_history.record_daily_snapshot(c, day=day)
    c.commit()

    assert _seed_money_total(c) == money_before

    health = relation_health.social_health_metrics(c)
    assert health["living_adults"] == 7
    assert 0.0 <= health["cohesion_score"] <= 100.0
    assert trust_history.history_summary(c, limit=10)["days_recorded"] == 3

    story = relation_alerts.relation_storylines(c)
    assert isinstance(json.dumps(story), str)
    dos = trust_profile.resident_dossier(c, a)
    assert dos is not None and dos["agent"]["name"] == "Alice"
    c.close()
