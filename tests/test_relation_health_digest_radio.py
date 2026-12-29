"""Cross-system tests for relation_health, relation_digest & WMNV Circle Morale Alert (v3.71-v3.74)."""
from __future__ import annotations

from miniville import (
    db as dbmod,
    hardship_events,
    radio,
    relation_digest,
    relation_health,
    trust_ledger,
)


def test_relation_health_digest_and_radio_morale_alert(tmp_path):
    p = tmp_path / "rh_rd_rad.db"
    conn = dbmod.connect(p)
    for aid, name, stress, social in ((1, "Ada", 82.0, 30.0), (2, "Bo", 78.0, 35.0)):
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
    trust_ledger.adjust_trust(conn, 1, 2, 10, trust_delta=-10.0, grudge_delta=10.0, reason="spat")
    hardship_events.ensure_hardship_schema(conn)
    conn.execute(
        "INSERT INTO hardship_events(day, kind, a_id, b_id, amount_cents, trigger, summary) "
        "VALUES "
        "(10, 'price_squeeze', 2, 1, 0, 'brownout', 'prices rose'), "
        "(10, 'pantry_split', 1, 2, 2500, 'low_wallet', 'shared groceries')"
    )
    conn.execute(
        "INSERT INTO social_cliques(id, day, name, size, avg_affinity, avg_trust, summary) "
        "VALUES (10, 10, 'Harbor Watch', 2, 10.0, 40.0, 'stressed circle')"
    )
    conn.execute("INSERT INTO clique_members(clique_id, agent_id) VALUES (10, 1), (10, 2)")
    conn.commit()

    health = relation_health.social_health_metrics(conn)
    assert health["hardship_events_7d"] == 2
    assert health["hardship_shared_cents"] == 2500
    assert health["table_rows"]["hardship_events"] == 2

    digest = relation_digest.build_relation_digest(conn)
    assert digest["hardship"] is not None
    assert digest["hardship"]["pantry_splits"] == 1
    rendered = relation_digest.format_relation_digest(digest)
    assert "Hardship:" in rendered
    assert "$25.00 shared" in rendered

    bulletin = radio.build_radio_civic_bulletin(conn)
    assert any("Circle Morale Alert:" in line for line in bulletin["bulletins"])
    conn.close()
