"""Tests for v4.67 sponsor trust_ledger boost on bridge-sponsored clique induction."""
from __future__ import annotations

from miniville import clique_welcome, db as dbmod, trust_ledger


def _add_adult(c, name: str) -> int:
    c.execute("INSERT INTO agents (name, age, sex, alive, is_child) VALUES (?, 30, 'F', 1, 0)", (name,))
    return int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])


def test_clique_welcome_boosts_sponsor_trust(tmp_path):
    p = tmp_path / "cw_v467.db"
    c = dbmod.connect(p)
    s1, s2, newcomer = _add_adult(c, "S1"), _add_adult(c, "S2"), _add_adult(c, "New")
    c.execute(
        "INSERT INTO social_cliques (day, name, size, avg_affinity, avg_trust, summary) VALUES (1, 'Harbor', 2, 60, 60, '')"
    )
    cid = int(c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"])
    c.execute("INSERT INTO clique_members (clique_id, agent_id) VALUES (?, ?)", (cid, s1))
    c.execute("INSERT INTO clique_members (clique_id, agent_id) VALUES (?, ?)", (cid, s2))

    # Newcomer strongly trusts both sponsors (>= 65.0)
    trust_ledger.adjust_trust(c, newcomer, s1, day=1, trust_delta=20.0, reason="friend")
    trust_ledger.adjust_trust(c, newcomer, s2, day=1, trust_delta=20.0, reason="friend")
    c.commit()

    res = clique_welcome.daily_clique_inductions(c, day=2)
    c.commit()
    assert res["inducted"] == 1

    for sp in (s1, s2):
        row = c.execute(
            "SELECT trust, reliability, reason FROM trust_scores WHERE a_id = ? AND b_id = ?",
            (sp, newcomer),
        ).fetchone()
        assert row is not None
        assert row["trust"] == 51.5
        assert row["reliability"] == 51.0
        assert row["reason"] == "clique_welcome"
    c.close()
