"""Tests for trust_ledger hooks inside encounters.py (v1.11)."""
from __future__ import annotations

from miniville import db as dbmod, encounters


def test_encounter_tone_updates_trust_ledger(tmp_path):
    p = tmp_path / "th_enc.db"
    c = dbmod.connect(p)
    c.execute("INSERT INTO places (name, kind, district, capacity) VALUES ('Riverside Diner', 'public', 'Downtown', 20)")
    pid = c.execute("SELECT id FROM places LIMIT 1").fetchone()["id"]
    for nm in ("Alice", "Bob"):
        c.execute(
            "INSERT INTO agents (name, age, sex, alive, is_child, standing, hobbies_json) VALUES (?, 30, 'F', 1, 0, 20, '[\"reading\"]')",
            (nm,),
        )
        aid = c.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        c.execute("INSERT INTO agent_state (agent_id, place_id, mood, social) VALUES (?, ?, 'content', 50)", (aid, pid))
    c.commit()

    rows = c.execute("SELECT * FROM agents ORDER BY id ASC").fetchall()
    a, b = rows[0], rows[1]

    orig_tone = encounters._interaction_tone
    try:
        encounters._interaction_tone = lambda *args, **kwargs: ("delightful", 5.0)
        encounters.interact(c, a, b, pid, tick=48 * 3, seed="enc-t")
        t1 = c.execute("SELECT trust FROM trust_scores WHERE a_id=? AND b_id=?", (a["id"], b["id"])).fetchone()["trust"]
        assert t1 > 50.0

        encounters._interaction_tone = lambda *args, **kwargs: ("hostile", -6.0)
        encounters.interact(c, a, b, pid, tick=48 * 4, seed="enc-t")
        row2 = c.execute("SELECT trust, grudge FROM trust_scores WHERE a_id=? AND b_id=?", (a["id"], b["id"])).fetchone()
        assert row2["trust"] < t1
        assert row2["grudge"] > 0.0
    finally:
        encounters._interaction_tone = orig_tone
    c.close()
