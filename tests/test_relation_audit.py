"""Tests for Bounded Relational Integrity Audit (v1.47)."""
from __future__ import annotations

from miniville import db as dbmod, relation_audit, trust_ledger


def test_audit_relations_passes_on_clean_db(tmp_path):
    p = tmp_path / "ra.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Alice', 30, 'F', 1, 0)")
    a = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES ('Bob', 31, 'M', 1, 0)")
    b = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    trust_ledger.adjust_trust(c, a, b, day=1, trust_delta=10, reason="friend")
    c.commit()

    res = relation_audit.audit_relations(c)
    assert res["ok"] is True
    assert all(v == 0 for v in res["issues"].values())
    c.close()
