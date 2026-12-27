"""Tests for Unified Notable Relational Events Feed (v1.71)."""
from __future__ import annotations

from miniville import db as dbmod, relation_alerts_feed
from miniville.events import NOTABLE, emit


def test_recent_relational_events_filters_to_relational_kinds(tmp_path):
    p = tmp_path / "raf.db"
    c = dbmod.connect(p)
    emit(c, 100, "weather_rain", importance=NOTABLE, summary="Rained")
    emit(c, 110, "bond_milestone", importance=NOTABLE, summary="Deep bond")
    emit(c, 120, "welcome_wagon", importance=NOTABLE, summary="Welcomed newcomer")
    c.commit()

    feed = relation_alerts_feed.recent_relational_events(c, limit=10)
    assert len(feed) == 2
    assert feed[0]["kind"] == "welcome_wagon"
    assert feed[1]["kind"] == "bond_milestone"
    c.close()
