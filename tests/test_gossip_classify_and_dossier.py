"""Tests for gossip._classify_reason hardship/default/crime/pantry ripples & resident_dossier enrichments (v3.79-v3.82)."""
from __future__ import annotations

from miniville import db as dbmod, gossip, hardship_events, trust_profile


def test_gossip_classify_reason_covers_hardship_default_crime_and_pantry():
    for neg in ("loan_default", "crime_victim", "hardship_flareup", "hardship_price_squeeze"):
        res = gossip._classify_reason(neg)
        assert res is not None and res[0] == "negative"

    for pos in ("pantry_split", "pantry_praise", "favor_repaid", "mentorship_graduated"):
        res = gossip._classify_reason(pos)
        assert res is not None and res[0] == "positive"

    assert gossip._classify_reason("unrelated_event") is None


def test_resident_dossier_includes_hardship_history_and_gossip_reputation(tmp_path):
    p = tmp_path / "dossier_hs.db"
    conn = dbmod.connect(p)
    for aid, name in ((1, "Ada"), (2, "Bo")):
        conn.execute(
            "INSERT INTO agents(id, name, age, sex, alive, is_child, standing) "
            "VALUES (?, ?, 35, 'F', 1, 0, 5)",
            (aid, name),
        )
        conn.execute(
            "INSERT OR REPLACE INTO agent_state(agent_id, money_cents) VALUES (?, 40000)",
            (aid,),
        )
    hardship_events.ensure_hardship_schema(conn)
    gossip.ensure_gossip_schema(conn)
    conn.execute(
        "INSERT INTO hardship_events(day, kind, a_id, b_id, amount_cents, trigger, summary) "
        "VALUES (10, 'pantry_split', 1, 2, 2500, 'low_wallet', 'Ada shared groceries with Bo')"
    )
    conn.execute(
        "INSERT INTO gossip_items(day, source_id, subject_id, clique_id, sentiment, reach_count, summary) "
        "VALUES "
        "(10, 2, 1, NULL, 'positive', 2, 'kind neighbor'), "
        "(11, 2, 1, NULL, 'positive', 1, 'generous again'), "
        "(12, 2, 1, NULL, 'negative', 1, 'sharp remark')"
    )
    conn.commit()

    dos = trust_profile.resident_dossier(conn, 1, limit=5)
    assert dos is not None
    assert len(dos["hardship_history"]) == 1
    assert dos["hardship_history"][0]["role"] == "actor"
    assert dos["gossip_reputation"] == {"positive": 2, "negative": 1, "net": 1}
    conn.close()
