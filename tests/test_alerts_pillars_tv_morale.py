"""Cross-system tests for relation_alerts hardship, social_influence pantry credit & TV morale ticker (v3.75-v3.78)."""
from __future__ import annotations

from miniville import (
    db as dbmod,
    hardship_events,
    relation_alerts,
    social_influence,
    trust_ledger,
    tv,
)


def test_alerts_pillars_and_tv_morale_ticker(tmp_path):
    p = tmp_path / "ap_tv.db"
    conn = dbmod.connect(p)
    for aid, name, stress, social in ((1, "HeroAda", 82.0, 32.0), (2, "NeighborBo", 78.0, 34.0)):
        conn.execute(
            "INSERT INTO agents(id, name, age, sex, alive, is_child, standing) "
            "VALUES (?, ?, 35, 'F', 1, 0, 5)",
            (aid, name),
        )
        conn.execute(
            "INSERT OR REPLACE INTO agent_state(agent_id, money_cents, stress, social) "
            "VALUES (?, 30000, ?, ?)",
            (aid, stress, social),
        )

    trust_ledger.ensure_trust_schema(conn)
    trust_ledger.adjust_trust(conn, 1, 2, 10, trust_delta=-10.0, grudge_delta=10.0, reason="spat")
    hardship_events.ensure_hardship_schema(conn)
    conn.execute(
        "INSERT INTO hardship_events(day, kind, a_id, b_id, amount_cents, trigger, summary) "
        "VALUES (10, 'pantry_split', 1, 2, 2500, 'low_wallet', 'HeroAda split groceries with NeighborBo')"
    )
    conn.execute(
        "INSERT INTO social_cliques(id, day, name, size, avg_affinity, avg_trust, summary) "
        "VALUES (10, 10, 'Harbor Watch', 2, 10.0, 40.0, 'tense group')"
    )
    conn.execute("INSERT INTO clique_members(clique_id, agent_id) VALUES (10, 1), (10, 2)")
    conn.commit()

    # 1. relation_alerts surfaces latest_hardship & headline
    storylines = relation_alerts.relation_storylines(conn)
    assert storylines["latest_hardship"] is not None
    assert any("Hardship:" in h for h in storylines["headlines"])

    # 2. social_influence credits pantry_splits_given (+4.0 social_capital)
    pillars = social_influence.top_social_pillars(conn, limit=5)
    assert len(pillars) >= 1
    assert pillars[0]["agent_id"] == 1
    assert pillars[0]["pantry_splits_given"] == 1
    assert pillars[0]["social_capital"] >= 4.0

    # 3. TV lower-third ticker broadcasts CIRCLE MORALE alert
    ticker = tv._broadcast_ticker(conn, 10 * 96)
    assert any(item.get("kind") == "clique_morale" for item in ticker)
    conn.close()
