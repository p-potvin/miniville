"""Tests for civic_resilience.resilience_headline (v5.36)."""
from miniville import civic_resilience, db


def test_resilience_headline_none_when_empty(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    civic_resilience.ensure_resilience_schema(c)
    assert civic_resilience.resilience_headline(c) is None


def test_resilience_headline_prefers_emergency(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    civic_resilience.ensure_resilience_schema(c)
    c.execute(
        "INSERT INTO civic_modernization(upgrade_key, label, completed_day, cost_cents, stewards_paid, effect_summary) "
        "VALUES ('municipal_battery_bank', 'Municipal Battery Bank', 15, 60000, 2, 'buffers storm brownouts')"
    )
    c.execute(
        "INSERT INTO resilience_events(day, trigger_kind, district, responders, battery_buffered, summary) "
        "VALUES (18, 'brownout', 'Harbor', 2, 1, 'Harbor brigade stabilized a brownout')"
    )
    c.commit()
    hl = civic_resilience.resilience_headline(c)
    assert hl is not None
    assert hl.startswith("Emergency alert:")
    assert "Harbor brigade stabilized" in hl
