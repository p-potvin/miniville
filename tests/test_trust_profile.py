"""Tests for Per-Resident Relational Dossier (v1.21)."""
from __future__ import annotations

from miniville import db as dbmod, trust_ledger, trust_profile


def test_resident_dossier_returns_bounded_summary(tmp_path):
    p = tmp_path / "tp.db"
    c = dbmod.connect(p)
    ids = []
    for nm in ("Alice", "Bob"):
        c.execute("INSERT INTO agents (name, age, sex, alive, is_child, standing) VALUES (?, 30, 'F', 1, 0, 15)", (nm,))
        ids.append(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    a, b = ids
    trust_ledger.adjust_trust(c, a, b, day=4, trust_delta=20, grudge_delta=0, reason="favor")
    trust_ledger.adjust_trust(c, b, a, day=4, trust_delta=-10, grudge_delta=8, reason="slander")
    c.commit()

    dos = trust_profile.resident_dossier(c, a)
    assert dos is not None
    assert dos["agent"]["name"] == "Alice"
    assert len(dos["trusted_by_agent"]) == 1
    assert dos["trusted_by_agent"][0]["name"] == "Bob"
    assert len(dos["active_grudges"]) == 1
    assert dos["active_grudges"][0]["direction"] == "receives"
    assert trust_profile.resident_dossier(c, 9999) is None
    c.close()
