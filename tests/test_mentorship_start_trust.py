"""Tests for bilateral trust_ledger seed when pair_mentors forms a mentorship."""
from miniville import db as dbmod
from miniville import mentorship, trust_ledger


def test_pair_mentors_seeds_bilateral_trust(tmp_path):
    conn = dbmod.connect(tmp_path / "t.db")
    try:
        trust_ledger.ensure_trust_schema(conn)
        conn.execute(
            "INSERT INTO places (name, kind, district, capacity, tags) VALUES ('Workshop', 'work', 'Center', 10, '[]')"
        )
        pid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            "INSERT INTO agents (name, age, alive, is_child, standing, occupation, work_place_id, skills_json, traits_json) "
            "VALUES ('Master', 52, 1, 0, 75, 'carpenter', ?, '[\"carpentry\"]', '{}')", (pid,)
        )
        mid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            "INSERT INTO agents (name, age, alive, is_child, standing, occupation, work_place_id, skills_json, traits_json) "
            "VALUES ('Junior', 22, 1, 0, 40, 'helper', ?, '[]', '{}')", (pid,)
        )
        aid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            "INSERT INTO jobs (agent_id, place_id, role, rank, wage_cents, shift_start, shift_end, work_days, started_tick) "
            "VALUES (?, ?, 'lead', 3, 6000, 8, 16, '0,1,2,3,4', 0)",
            (mid, pid),
        )
        conn.execute(
            "INSERT INTO jobs (agent_id, place_id, role, rank, wage_cents, shift_start, shift_end, work_days, started_tick) "
            "VALUES (?, ?, 'helper', 1, 3500, 8, 16, '0,1,2,3,4', 0)",
            (aid, pid),
        )
        conn.execute(
            "INSERT INTO trust_scores (a_id, b_id, trust, reliability, grudge) VALUES (?, ?, 50.0, 50.0, 0.0)",
            (mid, aid),
        )
        conn.execute(
            "INSERT INTO trust_scores (a_id, b_id, trust, reliability, grudge) VALUES (?, ?, 50.0, 50.0, 0.0)",
            (aid, mid),
        )

        paired = mentorship.pair_mentors(conn, tick=7 * 48, seed="ms1")
        assert paired == 1

        tm = conn.execute(
            "SELECT trust, reliability FROM trust_scores WHERE a_id = ? AND b_id = ?",
            (mid, aid),
        ).fetchone()
        ta = conn.execute(
            "SELECT trust, reliability FROM trust_scores WHERE a_id = ? AND b_id = ?",
            (aid, mid),
        ).fetchone()
        assert abs(float(tm["trust"]) - 53.0) < 1e-6
        assert abs(float(tm["reliability"]) - 52.0) < 1e-6
        assert abs(float(ta["trust"]) - 54.0) < 1e-6
        assert abs(float(ta["reliability"]) - 52.0) < 1e-6
    finally:
        conn.close()
