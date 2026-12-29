"""Cross-system tests for hardship -> crime pressure, clique gossip, TV ticker & radio bulletin (v3.47-v3.50)."""
from __future__ import annotations

from miniville import (
    crime,
    db as dbmod,
    hardship_events,
    outside_world,
    radio,
    trust_ledger,
    tv,
)


def _seed(conn):
    for aid, name, cents in (
        (1, "RichGiver", 160000),
        (2, "StrugglingA", 11000),
        (3, "CliquePeer1", 40000),
        (4, "CliquePeer2", 42000),
        (5, "RivalPeer", 50000),
    ):
        conn.execute(
            "INSERT INTO agents(id, name, age, sex, alive, is_child, standing) "
            "VALUES (?, ?, 33, 'F', 1, 0, 5)",
            (aid, name),
        )
        conn.execute(
            "INSERT OR REPLACE INTO agent_state(agent_id, money_cents, stress, fun) "
            "VALUES (?, ?, 30.0, 50.0)",
            (aid, cents),
        )


def test_hardship_scales_crime_propagates_clique_gossip_and_broadcasts(tmp_path):
    p = tmp_path / "hardship_links.db"
    conn = dbmod.connect(p)
    _seed(conn)
    outside_world.ensure_outside_world_schema(conn)
    trust_ledger.ensure_trust_schema(conn)

    base_prob = crime.effective_offend_prob(conn)
    assert base_prob == crime.P_OFFEND

    # Create a clique with struggling resident (2) and peers (3, 4)
    conn.execute(
        "INSERT INTO social_cliques(id, day, name, size, avg_affinity, avg_trust, summary) "
        "VALUES (10, 1, 'Corner Circle', 3, 20.0, 65.0, 'tight circle')"
    )
    for mid in (2, 3, 4):
        conn.execute("INSERT INTO clique_members(clique_id, agent_id) VALUES (10, ?)", (mid,))

    # Trigger price squeeze and trust for pantry split
    conn.execute(
        "INSERT INTO outside_world_log("
        "day, season, weather_condition, weather_severity, freight_status, "
        "freight_cargo, supply_index, price_multiplier, visitors, migration_pressure, summary"
        ") VALUES (8, 'winter', 'storm', 2, 'delayed', 'grain', 0.72, 1.20, 2, -0.05, 'delayed grain convoy')"
    )
    trust_ledger.adjust_trust(conn, 1, 2, 7, trust_delta=18.0, reason="neighbor")
    conn.commit()

    stats = hardship_events.daily_hardship_events(conn, day=8, tick=8 * 96, seed="hc-seed")
    assert stats["price_squeeze"] == 1
    assert stats["pantry_split"] == 1

    # Crime probability climbs when price strain + recent hardship_events combine
    elevated_prob = crime.effective_offend_prob(conn)
    assert elevated_prob > base_prob * 1.25

    # Both negative (price_squeeze) and positive (pantry_split) gossip reached the clique
    gossip_rows = conn.execute(
        "SELECT sentiment, clique_id, reach_count FROM gossip_items WHERE day = 8 ORDER BY id ASC"
    ).fetchall()
    sentiments = {str(r["sentiment"]): (r["clique_id"], int(r["reach_count"])) for r in gossip_rows}
    assert "negative" in sentiments
    assert sentiments["negative"][0] == 10
    assert sentiments["negative"][1] >= 2
    assert "positive" in sentiments
    assert sentiments["positive"][0] == 10
    assert sentiments["positive"][1] >= 2

    # Fellow clique peer gained trust in RichGiver via pantry praise
    peer_trust = conn.execute(
        "SELECT trust FROM trust_scores WHERE a_id = 3 AND b_id = 1"
    ).fetchone()
    assert peer_trust is not None
    assert float(peer_trust["trust"]) > 50.0

    # TV lower-third ticker and WMNV radio bulletin surface hardship alert
    ticker = tv._broadcast_ticker(conn, 8 * 96)
    assert any(item.get("kind") == "hardship" for item in ticker)

    bulletin = radio.build_radio_civic_bulletin(conn)
    assert any("Hardship Watch:" in line for line in bulletin["bulletins"])
    conn.close()
