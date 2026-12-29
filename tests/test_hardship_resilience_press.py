"""Integration tests for hardship_spike resilience trigger, status & newspaper routing (v3.63-v3.66)."""
from __future__ import annotations

from miniville import civic_resilience, db as dbmod, hardship_events, newspaper


def test_hardship_spike_triggers_resilience_and_newspaper_sections(tmp_path):
    p = tmp_path / "res_hs.db"
    conn = dbmod.connect(p)
    hardship_events.ensure_hardship_schema(conn)
    civic_resilience.ensure_resilience_schema(conn)

    assert civic_resilience._detect_trigger(conn, day=10) is None

    conn.execute(
        "INSERT INTO hardship_events(day, kind, a_id, b_id, amount_cents, trigger, summary) "
        "VALUES "
        "(9, 'price_squeeze', NULL, NULL, 0, 'brownout', 'prices climbed'), "
        "(10, 'feud_flareup', NULL, NULL, 0, 'storm', 'feud boiled over')"
    )
    conn.commit()

    assert civic_resilience._detect_trigger(conn, day=10) == ("hardship_spike", "Townwide")

    status = civic_resilience.resilience_status(conn, limit=5)
    assert status["hardship_events_7d"] == 2

    assert newspaper.SECTIONS["loan_default"] == "Working Life"
    assert newspaper.SECTIONS["hardship_feud_hearing"] == "Civic Life"
    assert newspaper.SECTIONS["hardship_wave"] == "Civic Life"
    conn.close()
