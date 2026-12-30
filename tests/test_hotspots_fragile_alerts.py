"""Tests for hardship_linked hotspots, loan_default fragile ties & hotspot alerts (v3.83-v3.86)."""
from __future__ import annotations

from miniville import (
    db as dbmod,
    hardship_events,
    relation_alerts,
    trust_fragile,
    trust_hotspots,
    trust_ledger,
)


def test_hotspots_fragile_ties_and_hotspot_alerts(tmp_path):
    p = tmp_path / "hf_alerts.db"
    conn = dbmod.connect(p)
    for aid, name in ((1, "Ada"), (2, "Bo"), (3, "Cy")):
        conn.execute(
            "INSERT INTO agents(id, name, age, sex, alive, is_child, standing) "
            "VALUES (?, ?, 36, 'F', 1, 0, 5)",
            (aid, name),
        )
        conn.execute(
            "INSERT OR REPLACE INTO agent_state(agent_id, money_cents) VALUES (?, 40000)",
            (aid,),
        )

    trust_ledger.ensure_trust_schema(conn)
    hardship_events.ensure_hardship_schema(conn)

    # Equal grudge for (1,2) and (1,3), but (1,2) has a hardship feud_flareup
    trust_ledger.adjust_trust(conn, 1, 2, 10, trust_delta=-5.0, grudge_delta=12.0, reason="spat")
    trust_ledger.adjust_trust(conn, 1, 3, 10, trust_delta=-5.0, grudge_delta=12.0, reason="spat")
    conn.execute(
        "INSERT INTO hardship_events(day, kind, a_id, b_id, amount_cents, trigger, summary) "
        "VALUES (10, 'feud_flareup', 1, 2, 0, 'brownout', 'Ada & Bo fought in the dark')"
    )

    # Fragile high-trust, low-reliability tie (2,3) with a defaulted loan
    trust_ledger.adjust_trust(conn, 2, 3, 10, trust_delta=18.0, reliability_delta=-12.0, reason="loan")
    conn.execute(
        "INSERT INTO loans(lender_id, borrower_id, place_id, principal_cents, "
        "remaining_cents, weekly_payment_cents, started_tick, missed_weeks, status) "
        "VALUES (2, 3, NULL, 10000, 10000, 2000, 0, 3, 'defaulted')"
    )
    conn.commit()

    # 1. hardship_linked pair ranks #1 with +5.0 heat_score boost
    spots = trust_hotspots.feud_hotspots(conn, limit=5)
    assert len(spots) >= 2
    assert spots[0]["a_id"] == 1 and spots[0]["b_id"] == 2
    assert spots[0]["hardship_linked"] is True
    assert spots[0]["heat_score"] == spots[1]["heat_score"] + 5.0

    # 2. fragile_ties flags defaulted loan
    ft = trust_fragile.fragile_ties(conn, limit=5)
    assert len(ft) == 1
    assert ft[0]["a_id"] == 2 and ft[0]["b_id"] == 3
    assert ft[0]["has_loan_default"] is True

    # 3. relation_alerts surfaces hottest_hotspot & headline
    st = relation_alerts.relation_storylines(conn)
    assert st["hottest_hotspot"] is not None
    assert st["hottest_hotspot"]["hardship_linked"] is True
    assert any("Hotspot:" in h and "hardship-fueled" in h for h in st["headlines"])
    conn.close()
