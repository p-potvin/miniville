"""Tests for Unified Daily Relational Digest (v1.41)."""
from __future__ import annotations

from miniville import db as dbmod, relation_digest, trust_ledger


def test_relation_digest_builds_and_formats(tmp_path):
    p = tmp_path / "rd.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child, standing) VALUES ('Alice', 30, 'F', 1, 0, 20)")
    a = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child, standing) VALUES ('Bob', 31, 'M', 1, 0, 10)")
    b = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
    trust_ledger.adjust_trust(c, b, a, day=1, trust_delta=20, reason="friend")
    c.commit()

    d = relation_digest.build_relation_digest(c)
    assert "health" in d and "top_pillars" in d and "household_solidarity" in d
    txt = relation_digest.format_relation_digest(d)
    assert "Cohesion:" in txt and "Alice" in txt
    c.close()
