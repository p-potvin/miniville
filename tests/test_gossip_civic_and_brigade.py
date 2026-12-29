"""Cross-module tests for gossip_items -> civic_reputation -> gazette_brief & fire_brigade brownout alerts (v3.39-v3.42)."""
from __future__ import annotations

from miniville import civic_reputation, db as dbmod, fire_brigade, gazette_brief, utilities


def test_gossip_sentiment_tilts_civic_reputation_and_gazette_buzz(tmp_path):
    p = tmp_path / "gos_civic.db"
    conn = dbmod.connect(p)
    for aid, name in ((1, "Speaker"), (2, "Praised"), (3, "Scandal")):
        conn.execute(
            "INSERT INTO agents(id, name, age, sex, alive, is_child, standing) VALUES (?, ?, 35, 'F', 1, 0, 5)",
            (aid, name),
        )
        conn.execute("INSERT OR REPLACE INTO agent_state(agent_id, money_cents) VALUES (?, 50000)", (aid,))

    conn.execute(
        "INSERT INTO gossip_items(day, source_id, subject_id, sentiment, reach_count, summary) "
        "VALUES (10, 1, 2, 'positive', 8, 'helped everyone'), "
        "(10, 1, 2, 'positive', 6, 'fixed porch'), "
        "(10, 1, 3, 'negative', 9, 'skipped bill')"
    )
    conn.commit()

    rep_pos = civic_reputation.civic_record(conn, 2, day=10)
    rep_neg = civic_reputation.civic_record(conn, 3, day=10)
    assert rep_pos["gossip_tilt"] > 0.0
    assert rep_neg["gossip_tilt"] < 0.0

    brief = gazette_brief.build_civic_brief(conn, limit=5)
    assert brief["gossip_buzz"] is not None
    assert brief["gossip_buzz"]["agent_id"] == 2
    conn.close()


def test_fire_brigade_brownout_alert_reads_utility_days(tmp_path):
    p = tmp_path / "fb_grid.db"
    conn = dbmod.connect(p)
    conn.execute(
        "INSERT INTO agents(id, name, age, sex, alive, is_child, standing) VALUES (1, 'CapAda', 38, 'F', 1, 0, 10)"
    )
    conn.execute("INSERT OR REPLACE INTO agent_state(agent_id, money_cents) VALUES (1, 90000)")
    utilities.ensure_utilities_schema(conn)
    conn.execute(
        "INSERT INTO utility_days(day, demand_mw, supply_mw, renewable_pct, grid_status, outage_district) "
        "VALUES (12, 4.5, 3.1, 45.0, 'brownout', 'Lakeshore')"
    )

    status, dist = fire_brigade.brownout_alert_district(conn, day=12)
    assert status == "brownout"
    assert dist == "Lakeshore"

    summary = fire_brigade.brigade_summary(conn)
    assert summary["latest_grid_status"] == "brownout"
    assert summary["brownout_alert_district"] == "Lakeshore"
    conn.close()
