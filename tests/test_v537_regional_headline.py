"""Tests for outside_world.regional_headline (v5.37)."""
from miniville import db, outside_world


def test_regional_headline_none_when_empty(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    outside_world.ensure_outside_world_schema(c)
    assert outside_world.regional_headline(c) is None


def test_regional_headline_formats_latest_row(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    outside_world.ensure_outside_world_schema(c)
    c.execute(
        """INSERT INTO outside_world_log(
               day, season, weather_condition, weather_severity,
               freight_status, freight_cargo, supply_index,
               price_multiplier, visitors, migration_pressure, summary
           ) VALUES (7, 'winter', 'storm', 2, 'delayed', 'heating fuel', 0.82, 1.15, 4, -0.2, 'Storm delay')"""
    )
    c.commit()
    hl = outside_world.regional_headline(c)
    assert hl is not None
    assert "day 7" in hl
    assert "freight delayed" in hl
    assert "prices x1.15" in hl
    assert "4 visitor(s)" in hl
