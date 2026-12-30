"""Tests for elevated CRIME PRESSURE ticker alert on TV."""
from miniville import db as dbmod
from miniville import hardship_events, tv


def test_tv_ticker_broadcasts_crime_pressure_when_hardships_spike(tmp_path):
    conn = dbmod.connect(tmp_path / "t.db")
    try:
        hardship_events.ensure_hardship_schema(conn)
        # 2 recent squeezes -> +20% offend prob (> 15% threshold)
        conn.execute(
            "INSERT INTO hardship_events (day, kind, a_id, b_id, amount_cents, summary) "
            "VALUES (4, 'price_squeeze', NULL, NULL, 0, 'Squeeze 1')"
        )
        conn.execute(
            "INSERT INTO hardship_events (day, kind, a_id, b_id, amount_cents, summary) "
            "VALUES (5, 'feud_flareup', NULL, NULL, 0, 'Flareup 1')"
        )
        items = tv._broadcast_ticker(conn, tick=5 * 48)
        alerts = [it for it in items if it.get("kind") == "crime_pressure"]
        assert len(alerts) == 1
        assert alerts[0]["badge"] == "🚨 CRIME PRESSURE"
        assert "theft risk" in alerts[0]["text"].lower()
    finally:
        conn.close()
