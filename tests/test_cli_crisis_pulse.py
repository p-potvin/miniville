"""Tests for the crisis-pulse CLI subcommand."""
from miniville import cli
from miniville import db as dbmod
from miniville import hardship_events, utilities


def test_cli_crisis_pulse_reports_live_pressure(tmp_path, capsys):
    db_path = tmp_path / "t.db"
    conn = dbmod.connect(db_path)
    try:
        utilities.ensure_utilities_schema(conn)
        hardship_events.ensure_hardship_schema(conn)
        conn.execute("INSERT INTO utility_days (day, grid_status) VALUES (2, 'brownout')")
        conn.execute(
            "INSERT INTO weather_days (day, condition, temp_f, severity) VALUES (2, 'storm', 35, 2)"
        )
        conn.execute(
            """INSERT INTO hardship_events (day, kind, a_id, b_id, amount_cents, summary)
               VALUES (2, 'price_squeeze', NULL, NULL, 0, 'Squeeze')"""
        )
        conn.commit()
    finally:
        conn.close()

    rc = cli.main(["--db", str(db_path), "crisis-pulse"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "grid=brownout" in out
    assert "weather_severity=2" in out
    assert "hardships_7d=1" in out
