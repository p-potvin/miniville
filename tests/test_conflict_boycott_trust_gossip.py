"""Tests for trust_ledger scars and negative gossip when a boycott begins."""
from miniville import conflict, gossip, trust_ledger
from miniville import db as dbmod
from miniville.rng import rng_for


def _find_seed(gid: int, day: int) -> str:
    for i in range(1000):
        s = f"boy-{i}"
        if rng_for(s, "boycott", gid, day).random() < conflict.BOYCOTT_P_DAY:
            return s
    raise RuntimeError("No triggering seed found")


def test_boycott_scars_trust_and_logs_negative_gossip(tmp_path):
    conn = dbmod.connect(tmp_path / "t.db")
    try:
        trust_ledger.ensure_trust_schema(conn)
        gossip.ensure_gossip_schema(conn)
        conn.execute(
            "INSERT INTO places (name, kind, district, capacity, tags) VALUES ('Clubhouse', 'civic', 'Center', 30, '[]')"
        )
        home_v = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            "INSERT INTO places (name, kind, district, capacity, tags) VALUES ('Diner', 'cafe', 'Center', 20, '[]')"
        )
        target_v = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            "INSERT INTO groups (name, kind, venue_id) VALUES ('Harbor Club', 'club', ?)",
            (home_v,),
        )
        gid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

        member_ids = []
        for i in range(6):
            conn.execute(
                "INSERT INTO agents (name, age, alive, is_child, standing) VALUES (?, 30, 1, 0, 50)",
                (f"Mem {i}",),
            )
            aid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
            conn.execute("INSERT INTO memberships (group_id, agent_id, role) VALUES (?, ?, 'member')", (gid, aid))
            member_ids.append(aid)

        conn.execute(
            "INSERT INTO agents (name, age, alive, is_child, standing) VALUES ('Clerk', 30, 1, 0, 50)"
        )
        clerk = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            "INSERT INTO jobs (agent_id, place_id, role, wage_cents, shift_start, shift_end, work_days, started_tick) "
            "VALUES (?, ?, 'clerk', 4000, 8, 16, '0,1,2,3,4', 0)",
            (clerk, target_v),
        )
        conn.execute(
            "INSERT INTO relationships (a_id, b_id, affinity, familiarity, label) VALUES (?, ?, -30.0, 20.0, 'rival')",
            (member_ids[0], clerk),
        )
        conn.execute(
            "INSERT INTO trust_scores (a_id, b_id, trust, reliability, grudge) VALUES (?, ?, 40.0, 50.0, 5.0)",
            (member_ids[0], clerk),
        )

        seed = _find_seed(gid, day=4)
        started = conflict.boycotts(conn, tick=4 * 48, seed=seed)
        assert len(started) == 1

        ts = conn.execute(
            "SELECT trust, grudge FROM trust_scores WHERE a_id = ? AND b_id = ?",
            (member_ids[0], clerk),
        ).fetchone()
        assert abs(float(ts["trust"]) - 34.0) < 1e-6
        assert abs(float(ts["grudge"]) - 11.0) < 1e-6

        g = conn.execute("SELECT sentiment, reach_count FROM gossip_items").fetchall()
        assert len(g) == 1
        assert g[0]["sentiment"] == "negative"
        assert g[0]["reach_count"] == 6
    finally:
        conn.close()
