"""Tests for positive gossip_items credit when a mentorship graduates."""
from miniville import db as dbmod
from miniville import gossip, mentorship, trust_ledger
from miniville.rng import rng_for


def _find_seed(aid: int, mid: int, day: int) -> str:
    for i in range(500):
        s = f"ment-{i}"
        if rng_for(s, "mentor_step", aid, mid, day).random() < mentorship.P_DAILY_LESSON:
            return s
    raise RuntimeError("No triggering seed found")


def test_mentorship_graduation_logs_positive_gossip_for_mentor(tmp_path):
    conn = dbmod.connect(tmp_path / "t.db")
    try:
        trust_ledger.ensure_trust_schema(conn)
        gossip.ensure_gossip_schema(conn)
        conn.execute(
            "INSERT INTO agents (name, age, alive, is_child, standing, skills_json, traits_json) "
            "VALUES ('Mentor', 52, 1, 0, 70, '[]', '{}')"
        )
        mid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            "INSERT INTO agents (name, age, alive, is_child, standing, skills_json, traits_json) "
            "VALUES ('Apprentice', 22, 1, 0, 45, '[]', '{}')"
        )
        aid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            "INSERT INTO agent_state (agent_id, money_cents, fun, stress) VALUES (?, 5000, 50.0, 20.0)",
            (mid,),
        )
        conn.execute(
            "INSERT INTO agent_state (agent_id, money_cents, fun, stress) VALUES (?, 3000, 50.0, 20.0)",
            (aid,),
        )
        lo, hi = sorted((mid, aid))
        conn.execute(
            "INSERT INTO relationships (a_id, b_id, affinity, familiarity, label) VALUES (?, ?, 30.0, 20.0, 'friend')",
            (lo, hi),
        )
        conn.execute(
            """INSERT INTO mentorships (apprentice_id, mentor_id, craft, lessons, target_lessons, status)
               VALUES (?, ?, 'carpentry', 4, 5, 'active')""",
            (aid, mid),
        )

        seed = _find_seed(aid, mid, day=5)
        res = mentorship.step_mentorships(conn, tick=5 * 48, seed=seed)
        assert res["graduated"] == 1

        g = conn.execute(
            "SELECT subject_id, sentiment, summary FROM gossip_items WHERE subject_id = ?",
            (mid,),
        ).fetchall()
        assert len(g) == 1
        assert g[0]["sentiment"] == "positive"
        assert "carpentry" in g[0]["summary"]
    finally:
        conn.close()
