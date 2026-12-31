"""Tests for trust_profile.dossier_headline (v5.38)."""
from miniville import db, trust_profile


def test_dossier_headline_none_when_missing(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    assert trust_profile.dossier_headline(c, 999) is None


def test_dossier_headline_formats_summary(tmp_path):
    c = db.connect(tmp_path / "t.db")
    db.init_db(c)
    c.executemany(
        "INSERT INTO agents(id, name, alive, standing) VALUES (?, ?, 1, ?)",
        [(1, "Alice", 64.0), (2, "Bob", 50.0)],
    )
    c.execute(
        "INSERT INTO trust_scores(a_id, b_id, trust, reliability, grudge, last_updated_day, reason) "
        "VALUES (2, 1, 75.0, 70.0, 0.0, 2, 'favor')"
    )
    c.commit()
    hl = trust_profile.dossier_headline(c, 1)
    assert hl is not None
    assert "Alice (standing 64):" in hl
    assert "1 ally/allies" in hl
    assert "0 grudge(s)" in hl
