"""Cross-system tests for clique_morale stress/gossip, clique_rivalry escalation & gazette morale_alert (v3.67-v3.70)."""
from __future__ import annotations

from miniville import (
    clique_morale,
    clique_rivalry,
    db as dbmod,
    gazette_brief,
    hardship_events,
    trust_ledger,
)


def test_clique_morale_rivalry_and_gazette_alert(tmp_path):
    p = tmp_path / "cm_cr_gb.db"
    conn = dbmod.connect(p)
    for aid, name, stress, social in (
        (1, "Ada", 80.0, 35.0),
        (2, "Bo", 76.0, 40.0),
    ):
        conn.execute(
            "INSERT INTO agents(id, name, age, sex, alive, is_child, standing) "
            "VALUES (?, ?, 34, 'F', 1, 0, 5)",
            (aid, name),
        )
        conn.execute(
            "INSERT OR REPLACE INTO agent_state(agent_id, money_cents, stress, social) "
            "VALUES (?, 30000, ?, ?)",
            (aid, stress, social),
        )

    trust_ledger.ensure_trust_schema(conn)
    trust_ledger.adjust_trust(conn, 1, 2, 10, trust_delta=-10.0, grudge_delta=12.0, reason="spat")
    conn.execute(
        "INSERT INTO social_cliques(id, day, name, size, avg_affinity, avg_trust, summary) "
        "VALUES (10, 10, 'Storm Watch', 2, 10.0, 40.0, 'tense group')"
    )
    conn.execute("INSERT INTO clique_members(clique_id, agent_id) VALUES (10, 1), (10, 2)")
    conn.execute(
        "INSERT INTO gossip_items(day, source_id, subject_id, clique_id, sentiment, reach_count, summary) "
        "VALUES (10, 1, 2, 10, 'negative', 2, 'rumor mill'), (10, 2, 1, 10, 'negative', 2, 'blame game')"
    )
    hardship_events.ensure_hardship_schema(conn)
    conn.execute(
        "INSERT INTO hardship_events(day, kind, a_id, b_id, amount_cents, trigger, summary) "
        "VALUES (10, 'feud_flareup', 1, 2, 0, 'brownout', 'storm feud')"
    )
    conn.commit()

    snap = clique_morale.clique_morale_snapshot(conn, limit=5)
    assert len(snap) == 1
    assert snap[0]["gossip_net"] == -2
    assert snap[0]["avg_stress"] == 78.0
    assert snap[0]["morale_score"] < 40.0

    riv_sum = clique_rivalry.clique_rivalry_summary(conn)
    assert riv_sum["hardship_flareups_7d"] == 1
    assert riv_sum["escalated"] is True

    brief = gazette_brief.build_civic_brief(conn, limit=5)
    assert brief["morale_alert"] is not None
    assert brief["morale_alert"]["name"] == "Storm Watch"
    assert any("Circle Morale:" in h for h in brief["headlines"])
    conn.close()
